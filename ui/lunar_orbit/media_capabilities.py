from dataclasses import dataclass
import math
import re


class CapabilityError(ValueError):
    pass


def number(value, maximum=10**15):
    if isinstance(value, bool):
        return None

    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(value) or not 0 < value <= maximum:
        return None

    return value


def text(value, maximum=128):
    return value[:maximum] if isinstance(value, str) else ""


@dataclass(frozen=True)
class MediaStream:
    format_id: str
    container: str
    video_codec: str
    audio_codec: str
    width: int | None
    height: int | None
    fps: float | None
    audio_bitrate: float | None
    video_bitrate: float | None
    sample_rate: int | None
    size_bytes: int | None
    approximate_size: bool

    @property
    def has_video(self):
        return self.video_codec not in ("", "none")

    @property
    def has_audio(self):
        return self.audio_codec not in ("", "none")


@dataclass(frozen=True)
class MediaCapabilities:
    media_id: str
    title: str
    duration: float | None
    streams: tuple[MediaStream, ...]

    @property
    def audio_available(self):
        return any(s.has_audio for s in self.streams)

    @property
    def video_available(self):
        return any(s.has_video for s in self.streams)

    @property
    def resolutions(self):
        return tuple(sorted({
            s.height for s in self.streams
            if s.has_video and s.height
        }, reverse=True))

    @property
    def maximum_height(self):
        return max(self.resolutions, default=None)

    @property
    def maximum_audio_bitrate(self):
        return max((
            s.audio_bitrate for s in self.streams
            if s.has_audio and s.audio_bitrate
        ), default=None)

    @property
    def separate_streams_available(self):
        return (
            any(s.has_video and not s.has_audio for s in self.streams)
            and any(s.has_audio and not s.has_video for s in self.streams)
        )

    def video_quality_options(self):
        if not self.video_available:
            return ()

        options = ["Лучшее доступное"]

        if self.maximum_height:
            options.extend(
                f"До {height}p"
                for height in (2160, 1440, 1080, 720, 480, 360)
                if height <= self.maximum_height
                and any(r <= height for r in self.resolutions)
            )

        return tuple(options)


def integer(value, maximum=10**15):
    result = number(value, maximum)
    return int(result) if result is not None else None


def parse_capabilities(payload, expected_id):
    if not isinstance(payload, dict):
        raise CapabilityError("Invalid metadata object")

    if payload.get("id") != expected_id:
        raise CapabilityError("Unexpected media identity")

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", expected_id):
        raise CapabilityError("Invalid media identity")

    if payload.get("is_live") or payload.get("live_status") in (
        "is_live", "is_upcoming"
    ):
        raise CapabilityError("Live media is not supported")

    formats = payload.get("formats")

    if not isinstance(formats, list) or len(formats) > 2048:
        raise CapabilityError("Invalid format collection")

    streams = []
    seen = set()

    for item in formats:
        if not isinstance(item, dict):
            continue

        # Do not expose protected formats as downloadable options.
        if item.get("has_drm"):
            continue

        format_id = text(item.get("format_id"))

        if not format_id or format_id in seen:
            continue

        vcodec = text(item.get("vcodec")).lower()
        acodec = text(item.get("acodec")).lower()

        if vcodec in ("", "none") and acodec in ("", "none"):
            continue

        exact_size = integer(item.get("filesize"))
        estimated_size = integer(item.get("filesize_approx"))

        stream = MediaStream(
            format_id=format_id,
            container=text(item.get("ext")).lower(),
            video_codec=vcodec,
            audio_codec=acodec,
            width=integer(item.get("width"), 32768),
            height=integer(item.get("height"), 32768),
            fps=number(item.get("fps"), 1000),
            audio_bitrate=number(item.get("abr"), 100000),
            video_bitrate=number(item.get("vbr"), 1000000),
            sample_rate=integer(item.get("asr"), 1000000),
            size_bytes=exact_size or estimated_size,
            approximate_size=(
                exact_size is None and estimated_size is not None
            )
        )

        seen.add(format_id)
        streams.append(stream)

    if not streams:
        raise CapabilityError("No supported media streams")

    return MediaCapabilities(
        media_id=expected_id,
        title=text(payload.get("title"), 4096),
        duration=number(payload.get("duration"), 10**8),
        streams=tuple(streams)
    )