import ast
import hashlib
import sys
import threading
from pathlib import Path

from media_engine import (
    MediaEngine,
    ConversionRequest,
    MediaConversionError
)

from media_process import (
    MediaProcess,
    MediaProcessCancelled
)

from media_validator import (
    MediaValidator,
    ValidationSpec
)

root = Path(__file__).resolve().parent
ffmpeg = Path(sys.argv[1])
ffprobe = Path(sys.argv[2])
fixtures = Path(sys.argv[3]).resolve(strict=True)

engine = MediaEngine(ffmpeg, ffprobe)
process = MediaProcess(ffmpeg)
validator = MediaValidator(ffmpeg, ffprobe)

library = root / "conversion-library"
library.mkdir()

source = fixtures / "synthetic-source.mkv"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expect(error, action):
    try:
        action()
    except error:
        return

    raise AssertionError(
        f"Expected {error.__name__}"
    )


source_hash = digest(source)

cases = [
    ("mp3", 128, None),
    ("mp3", 320, 44100),
    ("m4a", 256, 48000),
    ("opus", 160, 48000),
    ("flac", None, 48000),
    ("wav", None, 44100),
    ("mp4", None, None),
    ("webm", None, None),
    ("mkv", None, None)
]

for index, (fmt, bitrate, sample_rate) in enumerate(cases):
    events = []

    request = ConversionRequest(
        source=source,
        destination=library,
        filename=f"output-{index}.{fmt}",
        format=fmt,
        audio_bitrate=bitrate,
        sample_rate=sample_rate
    )

    result = engine.convert(
        request,
        on_event=events.append,
        timeout=120
    )

    assert result.media.path.exists()
    assert result.media.fully_decoded
    assert result.media.size_bytes > 0
    assert events[0].phase == "resolving"
    assert events[-1].phase == "completed"

    assert any(
        event.phase == "validating"
        for event in events
    )

    progress = [
        event.progress for event in events
        if event.progress is not None
    ]

    assert progress
    assert progress[-1].encoder_finished

    assert all(
        event.fraction is None
        or 0 <= event.fraction < 1
        for event in progress
    )

    assert digest(source) == source_hash

    print(
        f"[PASS] {fmt}: "
        f"audio={result.audio_strategy}, "
        f"video={result.video_strategy}, "
        f"{result.elapsed_seconds:.3f}s",
        flush=True
    )


print("[PASS] All nine conversion profiles")


request = ConversionRequest(
    source=fixtures / "video.mp4",
    destination=library,
    filename="compatible.mp4",
    format="mp4"
)

result = engine.convert(request)

assert result.audio_strategy == "copy"
assert result.video_strategy == "copy"

print("[PASS] Compatible MP4 stream copy")


request = ConversionRequest(
    source=source,
    destination=library,
    filename="hybrid.mp4",
    format="mp4"
)

result = engine.convert(request)

assert result.video_strategy == "copy"
assert result.audio_strategy == "encode"

print("[PASS] Hybrid conversion preserves video stream")


request = ConversionRequest(
    source=source,
    destination=library,
    filename="scaled.mp4",
    format="mp4",
    maximum_height=360
)

result = engine.convert(request)

assert result.video_strategy == "encode"

info = validator.inspect(result.media.path)

assert info.video[0].height == 360
assert info.video[0].width == 640

print("[PASS] Resolution reduction")


request = ConversionRequest(
    source=source,
    destination=library,
    filename="no-upscale.mp4",
    format="mp4",
    maximum_height=2160
)

result = engine.convert(request)

info = validator.inspect(result.media.path)

assert info.video[0].height == 720
assert result.video_strategy == "copy"

print("[PASS] No artificial upscaling")


video_only = root / "separate-video.mp4"

process.run([
    "-hide_banner",
    "-nostdin",
    "-loglevel", "error",
    "-n",
    "-i", str(fixtures / "video.mp4"),
    "-map", "0:V:0",
    "-c:v", "copy",
    "-an",
    str(video_only)
])

request = ConversionRequest(
    source=video_only,
    audio_source=fixtures / "audio.m4a",
    destination=library,
    filename="merged.mp4",
    format="mp4"
)

result = engine.convert(request)

info = validator.inspect(result.media.path)

assert info.audio
assert info.video
assert result.audio_strategy == "copy"
assert result.video_strategy == "copy"

print("[PASS] Separate audio and video stream merge")


expect(
    MediaConversionError,
    lambda: engine.convert(
        ConversionRequest(
            source=video_only,
            destination=library,
            filename="missing-audio.mp4",
            format="mp4"
        )
    )
)

result = engine.convert(
    ConversionRequest(
        source=video_only,
        destination=library,
        filename="video-only.mp4",
        format="mp4",
        require_audio=False
    )
)

info = validator.inspect(result.media.path)

assert info.video
assert not info.audio

print("[PASS] Explicit video-only handling")


expect(
    MediaConversionError,
    lambda: engine.convert(
        ConversionRequest(
            source=fixtures / "audio.wav",
            destination=library,
            filename="missing-video.mp4",
            format="mp4"
        )
    )
)

print("[PASS] Missing video rejected")


short_audio = root / "short.wav"

process.run([
    "-hide_banner",
    "-nostdin",
    "-loglevel", "error",
    "-n",
    "-f", "lavfi",
    "-i", "sine=frequency=440",
    "-t", "1",
    str(short_audio)
])

expect(
    MediaConversionError,
    lambda: engine.convert(
        ConversionRequest(
            source=video_only,
            audio_source=short_audio,
            destination=library,
            filename="mismatch.mp4",
            format="mp4"
        )
    )
)

print("[PASS] Mismatched stream duration rejected")


for fmt, filename, bitrate, rate in (
    ("exe", "invalid.exe", None, None),
    ("mp3", "invalid.wav", 128, None),
    ("mp3", "invalid.mp3", 999, None),
    ("flac", "invalid.flac", 320, None),
    ("opus", "invalid.opus", 160, 44100)
):
    expect(
        MediaConversionError,
        lambda f=fmt, n=filename, b=bitrate, r=rate:
            engine.convert(
                ConversionRequest(
                    source=source,
                    destination=library,
                    filename=n,
                    format=f,
                    audio_bitrate=b,
                    sample_rate=r
                )
            )
    )

print("[PASS] Invalid conversion profiles rejected")


sentinel = library / "collision.mp3"
sentinel.write_bytes(b"existing-user-data")
sentinel_hash = digest(sentinel)

result = engine.convert(
    ConversionRequest(
        source=source,
        destination=library,
        filename="collision.mp3",
        format="mp3"
    )
)

assert result.media.path.name == "collision (1).mp3"
assert digest(sentinel) == sentinel_hash

print("[PASS] End-to-end overwrite protection")


cancel = threading.Event()
cancel.set()

expect(
    MediaProcessCancelled,
    lambda: engine.convert(
        ConversionRequest(
            source=source,
            destination=library,
            filename="cancel-before.mp3",
            format="mp3"
        ),
        cancel=cancel
    )
)

assert not (library / "cancel-before.mp3").exists()

print("[PASS] Pre-cancelled conversion")


cancel = threading.Event()

def cancel_processing(event):
    if (
        event.phase == "processing"
        and event.progress is not None
    ):
        cancel.set()

expect(
    MediaProcessCancelled,
    lambda: engine.convert(
        ConversionRequest(
            source=source,
            destination=library,
            filename="cancel-active.webm",
            format="webm"
        ),
        cancel=cancel,
        on_event=cancel_processing
    )
)

assert not (library / "cancel-active.webm").exists()

print("[PASS] Active conversion cancellation")


cancel = threading.Event()

def cancel_validation(event):
    if event.phase == "validating":
        cancel.set()

expect(
    MediaProcessCancelled,
    lambda: engine.convert(
        ConversionRequest(
            source=source,
            destination=library,
            filename="cancel-validation.mp3",
            format="mp3"
        ),
        cancel=cancel,
        on_event=cancel_validation
    )
)

assert not (library / "cancel-validation.mp3").exists()

print("[PASS] Pre-publication cancellation")


def failing_notification(event):
    if event.phase == "completed":
        raise RuntimeError("Simulated UI notification failure")

result = engine.convert(
    ConversionRequest(
        source=source,
        destination=library,
        filename="committed.mp3",
        format="mp3"
    ),
    on_event=failing_notification
)

assert result.media.path.exists()

print("[PASS] Committed output survives notification failure")


assert digest(source) == source_hash
assert digest(sentinel) == sentinel_hash

for path in root.glob("*.py"):
    ast.parse(
        path.read_text(encoding="utf-8-sig"),
        filename=str(path)
    )

print("[PASS] Source integrity and Python syntax")
print("[PASS] MEDIA CONVERSION ENGINE")