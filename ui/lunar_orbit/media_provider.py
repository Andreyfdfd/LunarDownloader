"""Provider-independent media job orchestration."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
import math
import time

from media_acquisition import (
    AcquisitionRequest,
    MediaAcquisition,
    AcquisitionProgress,
    EXTENSIONS
)

from media_engine import (
    MediaEngine,
    ConversionRequest,
    ConversionEvent,
    ConversionResult,
    validate_request
)

from media_storage import check_cancel, check_path


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderStream:
    stream_id: str
    url: str
    extension: str
    audio: bool
    video: bool
    height: int = 0
    audio_bitrate: float = 0
    expected_bytes: int | None = None
    expected_sha256: str | None = None


@dataclass(frozen=True)
class ProviderMedia:
    provider_id: str
    media_id: str
    title: str
    streams: tuple[ProviderStream, ...]
    authorized: bool = False


@dataclass(frozen=True)
class StreamSelection:
    primary: ProviderStream
    secondary: ProviderStream | None = None


@dataclass(frozen=True)
class ProviderJob:
    provider_id: str
    media_id: str
    destination: Path
    filename: str
    format: str
    maximum_height: int | None = None
    audio_bitrate: int | None = None
    sample_rate: int | None = None
    require_audio: bool = True
    preserve_compatible: bool = True
    metadata: bool = True
    maximum_bytes: int = 10 * 1024**3


@dataclass(frozen=True)
class ProviderEvent:
    phase: str
    stream_index: int = 0
    stream_count: int = 0
    transfer: AcquisitionProgress | None = None
    conversion: ConversionEvent | None = None


@dataclass(frozen=True)
class ProviderResult:
    conversion: ConversionResult
    acquired_paths: tuple[Path, ...]
    received_bytes: int
    elapsed_seconds: float


class MediaProvider(Protocol):
    provider_id: str

    def resolve(
        self,
        media_id: str,
        *,
        cancel=None,
        timeout=60
    ) -> ProviderMedia:
        ...


class ProviderRegistry:
    def __init__(self):
        self._providers = {}

    def register(self, provider, acquisition):
        provider_id = provider.provider_id

        if (
            not isinstance(provider_id, str)
            or not 1 <= len(provider_id) <= 64
            or not provider_id.isascii()
            or not provider_id.replace("-", "").isalnum()
        ):
            raise ProviderError("Invalid provider identifier")

        if provider_id in self._providers:
            raise ProviderError("Provider already registered")

        if not isinstance(acquisition, MediaAcquisition):
            raise ProviderError("Invalid acquisition adapter")

        self._providers[provider_id] = (
            provider, acquisition
        )

    def get(self, provider_id):
        try:
            return self._providers[provider_id]
        except KeyError:
            raise ProviderError("Unknown provider") from None


def validate_media(media):
    if not isinstance(media, ProviderMedia):
        raise ProviderError("Invalid provider response")

    if media.authorized is not True:
        raise ProviderError("Source authorization required")

    if (
        not isinstance(media.streams, tuple)
        or not 1 <= len(media.streams) <= 2048
    ):
        raise ProviderError("Invalid stream collection")

    seen = set()

    for stream in media.streams:
        if not isinstance(stream, ProviderStream):
            raise ProviderError("Invalid stream")

        if (
            not isinstance(stream.stream_id, str)
            or not 1 <= len(stream.stream_id) <= 128
            or stream.stream_id in seen
        ):
            raise ProviderError("Invalid stream identifier")

        seen.add(stream.stream_id)

        if stream.extension not in EXTENSIONS:
            raise ProviderError("Unsupported stream container")

        if (
            type(stream.audio) is not bool
            or type(stream.video) is not bool
            or not (stream.audio or stream.video)
        ):
            raise ProviderError("Invalid stream capabilities")

        if (
            type(stream.height) is not int
            or not 0 <= stream.height <= 16384
            or (stream.video and stream.height == 0)
        ):
            raise ProviderError("Invalid stream resolution")

        if (
            type(stream.audio_bitrate) not in (int, float)
            or not math.isfinite(stream.audio_bitrate)
            or not 0 <= stream.audio_bitrate <= 100000
        ):
            raise ProviderError("Invalid stream bitrate")

        if stream.expected_bytes is not None and (
            type(stream.expected_bytes) is not int
            or not 1 <= stream.expected_bytes <= 100 * 1024**3
        ):
            raise ProviderError("Invalid stream size")


def select_streams(media, job):
    validate_media(media)

    audio_formats = {
        "mp3", "m4a", "opus", "flac", "wav"
    }

    audio_streams = [
        stream for stream in media.streams
        if stream.audio
    ]

    def audio_rank(stream):
        return (
            stream.audio_bitrate,
            not stream.video,
            stream.stream_id
        )

    if job.format in audio_formats:
        if not audio_streams:
            raise ProviderError("Audio stream unavailable")

        # Prefer dedicated audio to avoid unnecessary
        # video transfer.
        dedicated = [
            stream for stream in audio_streams
            if not stream.video
        ]

        return StreamSelection(
            max(dedicated or audio_streams, key=audio_rank)
        )

    video_streams = [
        stream for stream in media.streams
        if stream.video
    ]

    if not video_streams:
        raise ProviderError("Video stream unavailable")

    if job.require_audio and not audio_streams:
        raise ProviderError("Audio stream unavailable")

    if job.maximum_height is not None:
        eligible = [
            stream for stream in video_streams
            if stream.height <= job.maximum_height
        ]

        if eligible:
            video_streams = eligible
        else:
            minimum = min(
                stream.height for stream in video_streams
            )

            video_streams = [
                stream for stream in video_streams
                if stream.height == minimum
            ]

    def video_rank(stream):
        return (
            stream.height,
            stream.audio,
            stream.audio_bitrate,
            stream.stream_id
        )

    primary = max(video_streams, key=video_rank)

    if primary.audio or not job.require_audio:
        return StreamSelection(primary)

    dedicated = [
        stream for stream in audio_streams
        if not stream.video
    ]

    secondary = max(
        dedicated or audio_streams,
        key=audio_rank
    )

    return StreamSelection(primary, secondary)


class ProviderPipeline:
    def __init__(self, registry, engine, staging_root):
        self.registry = registry
        self.engine = engine
        self.staging_root = check_path(
            staging_root,
            directory=True
        )

    def execute(
        self,
        job,
        *,
        cancel=None,
        on_event=None,
        timeout=3600
    ):
        if not isinstance(job, ProviderJob):
            raise TypeError("ProviderJob required")

        if (
            not isinstance(job.media_id, str)
            or not 1 <= len(job.media_id) <= 2048
        ):
            raise ProviderError("Invalid media identifier")

        if (
            type(job.maximum_bytes) is not int
            or not 1 <= job.maximum_bytes <= 100 * 1024**3
        ):
            raise ProviderError("Invalid job transfer limit")

        if (
            type(timeout) not in (int, float)
            or not math.isfinite(timeout)
            or not 0 < timeout <= 86400
        ):
            raise ProviderError("Invalid job timeout")

        started = time.monotonic()

        def remaining():
            check_cancel(cancel)

            value = timeout - (
                time.monotonic() - started
            )

            if value <= 0:
                raise ProviderError("Job deadline exceeded")

            return value

        def emit(event):
            if on_event is not None:
                on_event(event)

        # Validate output settings before network activity.
        template = ConversionRequest(
            source=self.staging_root,
            destination=job.destination,
            filename=job.filename,
            format=job.format,
            audio_bitrate=job.audio_bitrate,
            sample_rate=job.sample_rate,
            maximum_height=job.maximum_height,
            require_audio=job.require_audio,
            preserve_compatible=job.preserve_compatible,
            metadata=job.metadata
        )

        validate_request(template)
        check_path(job.destination, directory=True)

        if job.format == "opus" and job.sample_rate == 44100:
            raise ProviderError("Opus requires 48000 Hz")

        provider, acquisition = self.registry.get(
            job.provider_id
        )

        emit(ProviderEvent("resolving"))

        media = provider.resolve(
            job.media_id,
            cancel=cancel,
            timeout=min(60, remaining())
        )

        remaining()
        validate_media(media)

        if (
            media.provider_id != job.provider_id
            or media.media_id != job.media_id
        ):
            raise ProviderError("Resolved media identity mismatch")

        selection = select_streams(media, job)

        streams = [selection.primary]

        if selection.secondary is not None:
            streams.append(selection.secondary)

        known_size = sum(
            stream.expected_bytes or 0
            for stream in streams
        )

        if known_size > job.maximum_bytes:
            raise ProviderError("Job size limit exceeded")

        # Check all selected URLs before transferring bytes.
        for stream in streams:
            acquisition._validate_request(
                AcquisitionRequest(
                    url=stream.url,
                    destination=self.staging_root,
                    maximum_bytes=job.maximum_bytes,
                    authorized=True,
                    expected_bytes=stream.expected_bytes,
                    expected_sha256=stream.expected_sha256,
                    extension=stream.extension
                )
            )

        paths = []
        received = 0

        for index, stream in enumerate(streams, start=1):
            remaining()

            available = job.maximum_bytes - received

            if available <= 0:
                raise ProviderError("Job size limit exhausted")

            def transfer_event(progress):
                emit(
                    ProviderEvent(
                        phase="downloading",
                        stream_index=index,
                        stream_count=len(streams),
                        transfer=progress
                    )
                )

            result = acquisition.acquire(
                AcquisitionRequest(
                    url=stream.url,
                    destination=self.staging_root,
                    maximum_bytes=available,
                    authorized=True,
                    expected_bytes=stream.expected_bytes,
                    expected_sha256=stream.expected_sha256,
                    extension=stream.extension
                ),
                cancel=cancel,
                on_progress=transfer_event,
                timeout=remaining()
            )

            paths.append(result.path)
            received += result.size_bytes

        remaining()

        request = ConversionRequest(
            source=paths[0],
            audio_source=paths[1] if len(paths) == 2 else None,
            destination=job.destination,
            filename=job.filename,
            format=job.format,
            audio_bitrate=job.audio_bitrate,
            sample_rate=job.sample_rate,
            maximum_height=job.maximum_height,
            require_audio=job.require_audio,
            preserve_compatible=job.preserve_compatible,
            metadata=job.metadata
        )

        def conversion_event(event):
            if event.phase != "completed":
                emit(
                    ProviderEvent(
                        phase=(
                            "processing"
                            if event.phase == "resolving"
                            else event.phase
                        ),
                        conversion=event
                    )
                )

        converted = self.engine.convert(
            request,
            cancel=cancel,
            on_event=conversion_event,
            timeout=remaining()
        )

        result = ProviderResult(
            conversion=converted,
            acquired_paths=tuple(paths),
            received_bytes=received,
            elapsed_seconds=time.monotonic() - started
        )

        # The publication commit point has already passed.
        try:
            emit(ProviderEvent("completed"))
        except Exception:
            pass

        return result