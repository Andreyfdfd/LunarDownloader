"""Local media inspection and validation for Lunar Downloader."""

from dataclasses import dataclass
from pathlib import Path
import json
import math
import stat

from media_process import MediaProcess


class MediaValidationError(RuntimeError):
    pass


@dataclass(frozen=True)
class StreamInfo:
    kind: str
    codec: str
    width: int | None
    height: int | None
    sample_rate: int | None
    channels: int | None
    bitrate: int | None
    attached_picture: bool


@dataclass(frozen=True)
class MediaInfo:
    path: Path
    size_bytes: int
    duration: float
    containers: tuple[str, ...]
    streams: tuple[StreamInfo, ...]

    @property
    def audio(self):
        return tuple(
            stream for stream in self.streams
            if stream.kind == "audio"
        )

    @property
    def video(self):
        return tuple(
            stream for stream in self.streams
            if stream.kind == "video"
            and not stream.attached_picture
        )

    @property
    def covers(self):
        return tuple(
            stream for stream in self.streams
            if stream.attached_picture
        )


@dataclass(frozen=True)
class ValidationSpec:
    format: str
    expected_duration: float | None = None
    maximum_height: int | None = None
    sample_rate: int | None = None
    require_audio: bool = True
    full_decode: bool = True


@dataclass(frozen=True)
class ValidationResult:
    info: MediaInfo
    fully_decoded: bool


FORMATS = {
    "mp3": (
        {"mp3"}, {"mp3"}, set()
    ),
    "m4a": (
        {"mov", "mp4", "m4a"}, {"aac"}, set()
    ),
    "opus": (
        {"ogg"}, {"opus"}, set()
    ),
    "flac": (
        {"flac"}, {"flac"}, set()
    ),
    "wav": (
        {"wav"}, {"pcm_s16le", "pcm_s24le", "pcm_s32le"}, set()
    ),
    "mp4": (
        {"mov", "mp4"}, {"aac"}, {"h264"}
    ),
    "webm": (
        {"webm"}, {"opus", "vorbis"}, {"vp8", "vp9", "av1"}
    ),
    "mkv": (
        {"matroska"}, None, None
    ),
}

AUDIO_FORMATS = frozenset(
    {"mp3", "m4a", "opus", "flac", "wav"}
)


def positive_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(number) or number <= 0:
        return None

    return number


def positive_integer(value, maximum):
    number = positive_number(value)

    if (
        number is None
        or number > maximum
        or not number.is_integer()
    ):
        return None

    return int(number)


def safe_local_file(path):
    path = Path(path)

    if not path.is_absolute():
        raise MediaValidationError("Absolute file path required")

    if str(path).startswith(("\\\\", "//")):
        raise MediaValidationError("Network paths not supported")

    try:
        for part in (path, *path.parents):
            details = part.lstat()

            if stat.S_ISLNK(details.st_mode):
                raise MediaValidationError(
                    "Symbolic links not supported"
                )

            if getattr(
                details, "st_file_attributes", 0
            ) & getattr(
                stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400
            ):
                raise MediaValidationError(
                    "Reparse points not supported"
                )

        details = path.stat()

        if not stat.S_ISREG(details.st_mode):
            raise MediaValidationError(
                "Regular media file required"
            )

        if details.st_size <= 0:
            raise MediaValidationError("Empty media file")

        return path.resolve(strict=True)

    except OSError as exc:
        raise MediaValidationError(
            "Media file unavailable"
        ) from exc


def file_identity(path):
    details = path.stat()

    return (
        details.st_dev,
        details.st_ino,
        details.st_size,
        details.st_mtime_ns
    )


class MediaValidator:
    def __init__(self, ffmpeg, ffprobe):
        self.ffmpeg = MediaProcess(ffmpeg)
        self.ffprobe = MediaProcess(ffprobe)

    def inspect(self, path, *, cancel=None, timeout=30):
        path = safe_local_file(path)
        before = file_identity(path)

        result = self.ffprobe.run(
            [
                "-v", "error",
                "-protocol_whitelist", "file",
                "-format_whitelist",
                "mp3,mov,ogg,flac,wav,matroska,webm",
                "-show_format",
                "-show_streams",
                "-of", "json",
                str(path)
            ],
            cancel=cancel,
            timeout=timeout
        )

        if result.stderr.strip():
            raise MediaValidationError(
                "FFprobe reported media errors"
            )

        try:
            payload = json.loads(
                result.stdout.decode("utf-8")
            )
        except (UnicodeError, ValueError) as exc:
            raise MediaValidationError(
                "Invalid inspection response"
            ) from exc

        if not isinstance(payload, dict):
            raise MediaValidationError(
                "Invalid inspection object"
            )

        metadata = payload.get("format")
        raw_streams = payload.get("streams")

        if (
            not isinstance(metadata, dict)
            or not isinstance(raw_streams, list)
            or not 1 <= len(raw_streams) <= 64
        ):
            raise MediaValidationError(
                "Invalid media structure"
            )

        duration = positive_number(
            metadata.get("duration")
        )

        if duration is None or duration > 86400 * 7:
            raise MediaValidationError(
                "Unsupported or unknown duration"
            )

        containers = tuple(
            item.strip()
            for item in str(
                metadata.get("format_name", "")
            ).split(",")
            if item.strip()
        )

        if not containers:
            raise MediaValidationError(
                "Unknown media container"
            )

        streams = []

        for raw in raw_streams:
            if not isinstance(raw, dict):
                raise MediaValidationError(
                    "Malformed stream"
                )

            kind = raw.get("codec_type")
            codec = raw.get("codec_name")

            if kind not in ("audio", "video"):
                continue

            if not isinstance(codec, str) or not codec:
                raise MediaValidationError(
                    "Unknown stream codec"
                )

            disposition = raw.get("disposition", {})

            if not isinstance(disposition, dict):
                raise MediaValidationError(
                    "Malformed stream disposition"
                )

            stream = StreamInfo(
                kind=kind,
                codec=codec,
                width=positive_integer(
                    raw.get("width"), 32768
                ),
                height=positive_integer(
                    raw.get("height"), 32768
                ),
                sample_rate=positive_integer(
                    raw.get("sample_rate"), 1000000
                ),
                channels=positive_integer(
                    raw.get("channels"), 256
                ),
                bitrate=positive_integer(
                    raw.get("bit_rate"), 10**12
                ),
                attached_picture=(
                    kind == "video"
                    and disposition.get("attached_pic") == 1
                )
            )

            if kind == "audio" and (
                stream.sample_rate is None
                or stream.channels is None
            ):
                raise MediaValidationError(
                    "Invalid audio stream"
                )

            if kind == "video" and (
                stream.width is None
                or stream.height is None
            ):
                raise MediaValidationError(
                    "Invalid video stream"
                )

            streams.append(stream)

        if not streams:
            raise MediaValidationError(
                "No supported media streams"
            )

        if file_identity(path) != before:
            raise MediaValidationError(
                "Media changed during inspection"
            )

        return MediaInfo(
            path=path,
            size_bytes=before[2],
            duration=duration,
            containers=containers,
            streams=tuple(streams)
        )

    def validate(
        self,
        path,
        spec,
        *,
        cancel=None,
        timeout=120
    ):
        if not isinstance(spec, ValidationSpec):
            raise TypeError("ValidationSpec required")

        fmt = spec.format.lower()

        if fmt not in FORMATS:
            raise MediaValidationError(
                "Unsupported target format"
            )

        if spec.expected_duration is not None:
            expected = positive_number(
                spec.expected_duration
            )

            if expected is None:
                raise MediaValidationError(
                    "Invalid expected duration"
                )

        if spec.maximum_height is not None and (
            type(spec.maximum_height) is not int
            or not 1 <= spec.maximum_height <= 32768
        ):
            raise MediaValidationError(
                "Invalid height limit"
            )

        if spec.sample_rate is not None and (
            type(spec.sample_rate) is not int
            or not 1 <= spec.sample_rate <= 1000000
        ):
            raise MediaValidationError(
                "Invalid sample rate"
            )

        path = safe_local_file(path)
        before = file_identity(path)

        if path.suffix.lower() != "." + fmt:
            raise MediaValidationError(
                "Unexpected file extension"
            )

        info = self.inspect(
            path, cancel=cancel, timeout=min(timeout, 30)
        )

        containers, audio_codecs, video_codecs = FORMATS[fmt]

        if not containers.intersection(info.containers):
            raise MediaValidationError(
                "Unexpected media container"
            )

        if fmt in AUDIO_FORMATS:
            if not info.audio or info.video:
                raise MediaValidationError(
                    "Unexpected audio-only structure"
                )
        else:
            if not info.video:
                raise MediaValidationError(
                    "Required video stream missing"
                )

            if spec.require_audio and not info.audio:
                raise MediaValidationError(
                    "Required audio stream missing"
                )

        if audio_codecs is not None and any(
            stream.codec not in audio_codecs
            for stream in info.audio
        ):
            raise MediaValidationError(
                "Unexpected audio codec"
            )

        if video_codecs is not None and any(
            stream.codec not in video_codecs
            for stream in info.video
        ):
            raise MediaValidationError(
                "Unexpected video codec"
            )

        if spec.expected_duration is not None:
            tolerance = max(
                0.25,
                min(2.0, expected * 0.005)
            )

            if abs(info.duration - expected) > tolerance:
                raise MediaValidationError(
                    "Unexpected media duration"
                )

        if spec.maximum_height is not None and any(
            stream.height > spec.maximum_height
            for stream in info.video
        ):
            raise MediaValidationError(
                "Video exceeds requested height"
            )

        if spec.sample_rate is not None and any(
            stream.sample_rate != spec.sample_rate
            for stream in info.audio
        ):
            raise MediaValidationError(
                "Unexpected audio sample rate"
            )

        if spec.full_decode:
            result = self.ffmpeg.run(
                [
                    "-hide_banner",
                    "-nostdin",
                    "-v", "error",
                    "-xerror",
                    "-err_detect", "explode",
                    "-protocol_whitelist", "file",
                    "-format_whitelist",
                    "mp3,mov,ogg,flac,wav,matroska,webm",
                    "-i", str(path),
                    "-map", "0:a?",
                    "-map", "0:v?",
                    "-f", "null", "-"
                ],
                cancel=cancel,
                timeout=timeout
            )

            if result.stderr.strip():
                raise MediaValidationError(
                    "Media decoding errors"
                )

        if file_identity(path) != before:
            raise MediaValidationError(
                "Media changed during validation"
            )

        return ValidationResult(
            info=info,
            fully_decoded=spec.full_decode
        )