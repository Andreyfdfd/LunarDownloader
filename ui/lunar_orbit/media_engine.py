"""Local conversion orchestration for Lunar Downloader."""

from dataclasses import dataclass
from pathlib import Path
import math
import time

from media_process import MediaProcess, MediaProgress
from media_validator import (
    MediaValidator,
    ValidationSpec,
    FORMATS,
    AUDIO_FORMATS,
    file_identity,
    safe_local_file
)
from media_storage import (
    MediaTransaction,
    PublishedMedia,
    check_cancel,
    check_name
)


class MediaConversionError(RuntimeError):
    pass


AUDIO_PROFILES = {
    "mp3": ("libmp3lame", (128, 192, 256, 320)),
    "m4a": ("aac", (128, 192, 256)),
    "opus": ("libopus", (96, 128, 160, 192)),
    "flac": ("flac", ()),
    "wav": ("pcm_s16le", ())
}

VIDEO_PROFILES = {
    "mp4": (
        "libx264",
        frozenset({"h264"}),
        "aac",
        frozenset({"aac"})
    ),
    "webm": (
        "libvpx-vp9",
        frozenset({"vp8", "vp9", "av1"}),
        "libopus",
        frozenset({"opus", "vorbis"})
    )
}

INPUT_OPTIONS = (
    "-protocol_whitelist", "file",
    "-format_whitelist",
    "mp3,mov,ogg,flac,wav,matroska,webm"
)


@dataclass(frozen=True)
class ConversionRequest:
    source: Path
    destination: Path
    filename: str
    format: str
    audio_source: Path | None = None
    audio_bitrate: int | None = None
    sample_rate: int | None = None
    maximum_height: int | None = None
    preserve_compatible: bool = True
    require_audio: bool = True
    metadata: bool = True


@dataclass(frozen=True)
class ConversionPlan:
    arguments: tuple[str, ...]
    duration: float
    audio_strategy: str
    video_strategy: str
    validation: ValidationSpec


@dataclass(frozen=True)
class ConversionEvent:
    phase: str
    progress: MediaProgress | None = None


@dataclass(frozen=True)
class ConversionResult:
    media: PublishedMedia
    audio_strategy: str
    video_strategy: str
    elapsed_seconds: float


def validate_request(request):
    if not isinstance(request, ConversionRequest):
        raise TypeError("ConversionRequest required")

    if request.format not in FORMATS:
        raise MediaConversionError("Unsupported format")

    check_name(request.filename)

    if Path(request.filename).suffix.lower() != "." + request.format:
        raise MediaConversionError("Filename format mismatch")

    for name in (
        "preserve_compatible",
        "require_audio",
        "metadata"
    ):
        if type(getattr(request, name)) is not bool:
            raise MediaConversionError("Invalid boolean option")

    if request.sample_rate is not None and (
        type(request.sample_rate) is not int
        or request.sample_rate not in (44100, 48000)
    ):
        raise MediaConversionError("Unsupported sample rate")

    if request.maximum_height is not None and (
        type(request.maximum_height) is not int
        or request.maximum_height not in (
            360, 480, 720, 1080, 1440, 2160
        )
    ):
        raise MediaConversionError("Unsupported resolution")

    if request.format in AUDIO_FORMATS:
        if request.maximum_height is not None:
            raise MediaConversionError(
                "Video resolution on audio request"
            )

        if request.audio_source is not None:
            raise MediaConversionError(
                "Separate audio input is video-only"
            )

        allowed = AUDIO_PROFILES[request.format][1]

        if request.audio_bitrate is not None and (
            type(request.audio_bitrate) is not int
            or request.audio_bitrate not in allowed
        ):
            raise MediaConversionError(
                "Unsupported audio bitrate"
            )

    else:
        if request.audio_bitrate is not None:
            raise MediaConversionError(
                "Explicit video audio bitrate not supported"
            )

        if request.sample_rate is not None:
            raise MediaConversionError(
                "Explicit video sample rate not supported"
            )


class MediaEngine:
    def __init__(self, ffmpeg, ffprobe):
        self.process = MediaProcess(ffmpeg)
        self.validator = MediaValidator(ffmpeg, ffprobe)

    def plan(self, request, *, cancel=None):
        validate_request(request)
        check_cancel(cancel)

        source = safe_local_file(request.source)

        primary = self.validator.inspect(
            source, cancel=cancel
        )

        separate = None
        audio_path = None

        if request.audio_source is not None:
            audio_path = safe_local_file(
                request.audio_source
            )

            if audio_path == source:
                raise MediaConversionError(
                    "Duplicate input path"
                )

            separate = self.validator.inspect(
                audio_path, cancel=cancel
            )

            if not separate.audio:
                raise MediaConversionError(
                    "Separate audio stream missing"
                )

            tolerance = max(
                0.25,
                min(2.0, primary.duration * 0.005)
            )

            if abs(
                primary.duration - separate.duration
            ) > tolerance:
                raise MediaConversionError(
                    "Input durations do not match"
                )

        audio_info = separate or primary

        audio = (
            audio_info.audio[0]
            if audio_info.audio else None
        )

        video = (
            primary.video[0]
            if primary.video else None
        )

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-loglevel", "error",
            "-xerror",
            "-n",
            "-progress", "pipe:1",
            "-nostats",
            *INPUT_OPTIONS,
            "-i", str(source)
        ]

        if audio_path is not None:
            arguments += [
                *INPUT_OPTIONS,
                "-i", str(audio_path)
            ]

        arguments += [
            "-map_metadata", "0" if request.metadata else "-1",
            "-map_chapters", "-1",
            "-sn", "-dn"
        ]

        audio_strategy = "none"
        video_strategy = "none"

        fmt = request.format

        if fmt in AUDIO_FORMATS:
            if audio is None:
                raise MediaConversionError(
                    "Required audio stream missing"
                )

            encoder, allowed = AUDIO_PROFILES[fmt]

            arguments += [
                "-map", "0:a:0",
                "-vn",
                "-c:a", encoder
            ]

            audio_strategy = "encode"

            if allowed:
                bitrate = (
                    request.audio_bitrate
                    if request.audio_bitrate is not None
                    else allowed[-1]
                )

                arguments += ["-b:a", f"{bitrate}k"]

            if request.sample_rate is not None:
                arguments += [
                    "-ar", str(request.sample_rate)
                ]

            if fmt == "opus":
                arguments += ["-ar", "48000"]

                if request.sample_rate == 44100:
                    raise MediaConversionError(
                        "Opus output uses 48000 Hz"
                    )

        else:
            if video is None:
                raise MediaConversionError(
                    "Required video stream missing"
                )

            if request.require_audio and audio is None:
                raise MediaConversionError(
                    "Required audio stream missing"
                )

            # Uppercase V excludes attached cover pictures.
            arguments += ["-map", "0:V:0"]

            needs_scale = (
                request.maximum_height is not None
                and video.height > request.maximum_height
            )

            if fmt == "mkv":
                video_encoder = "libx264"
                video_compatible = True
                audio_encoder = "aac"
                audio_compatible = True
            else:
                (
                    video_encoder,
                    video_codecs,
                    audio_encoder,
                    audio_codecs
                ) = VIDEO_PROFILES[fmt]

                video_compatible = (
                    video.codec in video_codecs
                )

                audio_compatible = (
                    audio is not None
                    and audio.codec in audio_codecs
                )

            if (
                request.preserve_compatible
                and video_compatible
                and not needs_scale
            ):
                arguments += ["-c:v", "copy"]
                video_strategy = "copy"
            else:
                arguments += ["-c:v", video_encoder]
                video_strategy = "encode"

                if video_encoder == "libx264":
                    arguments += [
                        "-preset", "fast",
                        "-crf", "20",
                        "-pix_fmt", "yuv420p"
                    ]
                else:
                    arguments += [
                        "-deadline", "good",
                        "-cpu-used", "4",
                        "-crf", "30",
                        "-b:v", "0",
                        "-pix_fmt", "yuv420p"
                    ]

                if needs_scale:
                    arguments += [
                        "-vf",
                        f"scale=-2:{request.maximum_height}"
                    ]

            if audio is not None:
                audio_index = 1 if separate else 0

                arguments += [
                    "-map", f"{audio_index}:a:0"
                ]

                if (
                    request.preserve_compatible
                    and audio_compatible
                ):
                    arguments += ["-c:a", "copy"]
                    audio_strategy = "copy"
                else:
                    arguments += [
                        "-c:a", audio_encoder,
                        "-b:a",
                        "160k" if audio_encoder == "libopus"
                        else "192k"
                    ]
                    audio_strategy = "encode"
            else:
                arguments += ["-an"]

            if fmt == "mp4":
                arguments += [
                    "-movflags", "+faststart"
                ]

        expected_rate = request.sample_rate

        if fmt == "opus":
            expected_rate = 48000

        validation = ValidationSpec(
            format=fmt,
            expected_duration=primary.duration,
            maximum_height=request.maximum_height,
            sample_rate=expected_rate,
            require_audio=request.require_audio,
            full_decode=True
        )

        return ConversionPlan(
            arguments=tuple(arguments),
            duration=primary.duration,
            audio_strategy=audio_strategy,
            video_strategy=video_strategy,
            validation=validation
        )

    def convert(
        self,
        request,
        *,
        cancel=None,
        on_event=None,
        timeout=3600
    ):
        started = time.monotonic()

        if (
            type(timeout) not in (int, float)
            or not math.isfinite(timeout)
            or not 0 < timeout <= 86400
        ):
            raise MediaConversionError("Invalid timeout")

        validate_request(request)
        check_cancel(cancel)

        def emit(phase, progress=None):
            if on_event is not None:
                on_event(
                    ConversionEvent(phase, progress)
                )

        def remaining():
            value = timeout - (
                time.monotonic() - started
            )

            if value <= 0:
                raise MediaConversionError(
                    "Conversion deadline exceeded"
                )

            return value

        emit("resolving")

        source = safe_local_file(request.source)
        identities = {
            source: file_identity(source)
        }

        if request.audio_source is not None:
            audio_path = safe_local_file(
                request.audio_source
            )
            identities[audio_path] = file_identity(
                audio_path
            )

        plan = self.plan(
            request, cancel=cancel
        )

        check_cancel(cancel)
        remaining()

        with MediaTransaction(
            request.destination,
            request.filename
        ) as transaction:

            emit("processing")

            def progress(event):
                emit("processing", event)

            self.process.run(
                [
                    *plan.arguments,
                    str(transaction.staging_path)
                ],
                cancel=cancel,
                timeout=remaining(),
                duration=plan.duration,
                on_progress=progress
            )

            check_cancel(cancel)

            for path, identity in identities.items():
                if file_identity(path) != identity:
                    raise MediaConversionError(
                        "Source changed during conversion"
                    )

            emit("validating")

            published = transaction.publish(
                self.validator,
                plan.validation,
                cancel=cancel,
                timeout=remaining()
            )

        result = ConversionResult(
            media=published,
            audio_strategy=plan.audio_strategy,
            video_strategy=plan.video_strategy,
            elapsed_seconds=time.monotonic() - started
        )

        # A UI notification failure must not invalidate
        # an already committed file.
        try:
            emit("completed")
        except Exception:
            pass

        return result