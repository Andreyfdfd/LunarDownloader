import ast
import sys
import hashlib
import threading
from pathlib import Path

from media_validator import (
    MediaValidator,
    MediaValidationError,
    ValidationSpec
)

from media_process import (
    MediaProcess,
    MediaProcessError,
    MediaProcessCancelled
)

root = Path(__file__).resolve().parent
ffmpeg = Path(sys.argv[1])
ffprobe = Path(sys.argv[2])
fixtures = Path(sys.argv[3]).resolve(strict=True)

validator = MediaValidator(ffmpeg, ffprobe)
engine = MediaProcess(ffmpeg)

def expect_failure(action, errors=(
    MediaValidationError, MediaProcessError
)):
    try:
        action()
    except errors:
        return

    raise AssertionError("Invalid media was accepted")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


cases = [
    ("audio-128.mp3", "mp3"),
    ("audio-320.mp3", "mp3"),
    ("audio.m4a", "m4a"),
    ("audio.opus", "opus"),
    ("audio.flac", "flac"),
    ("audio.wav", "wav"),
    ("video.mp4", "mp4"),
    ("video.webm", "webm"),
    ("video.mkv", "mkv")
]

for filename, fmt in cases:
    path = fixtures / filename
    before = digest(path)

    result = validator.validate(
        path,
        ValidationSpec(
            format=fmt,
            expected_duration=6,
            maximum_height=720
        )
    )

    assert result.fully_decoded
    assert result.info.size_bytes == path.stat().st_size
    assert result.info.audio
    assert digest(path) == before

    print("[PASS] Full validation:", filename)


result = validator.validate(
    fixtures / "audio.wav",
    ValidationSpec(
        format="wav",
        sample_rate=48000,
        full_decode=False
    )
)

assert not result.fully_decoded
assert result.info.audio[0].sample_rate == 48000

print("[PASS] Structural-only validation")


expect_failure(
    lambda: validator.validate(
        fixtures / "audio.wav",
        ValidationSpec("wav", sample_rate=44100)
    )
)

expect_failure(
    lambda: validator.validate(
        fixtures / "video.mp4",
        ValidationSpec("mp4", maximum_height=480)
    )
)

expect_failure(
    lambda: validator.validate(
        fixtures / "audio-320.mp3",
        ValidationSpec("mp3", expected_duration=20)
    )
)

expect_failure(
    lambda: validator.validate(
        fixtures / "audio-320.mp3",
        ValidationSpec("flac")
    )
)

print("[PASS] Duration, format, sample rate and resolution restrictions")


empty = root / "empty.mp3"
empty.write_bytes(b"")

invalid = root / "invalid.mp3"
invalid.write_bytes(b"not media" * 100)

wrong = root / "wrong-container.mp3"
wrong.write_bytes(
    (fixtures / "audio.wav").read_bytes()
)

for path in (
    empty,
    invalid,
    wrong,
    root / "missing.mp3"
):
    expect_failure(
        lambda p=path: validator.validate(
            p, ValidationSpec("mp3")
        )
    )

expect_failure(
    lambda: validator.inspect(Path("relative.mp3"))
)

expect_failure(
    lambda: validator.inspect(root)
)

print("[PASS] Empty, invalid, missing and mislabeled files rejected")


original = (fixtures / "video.mp4").read_bytes()
truncated = root / "truncated.mp4"

truncated.write_bytes(
    original[:len(original) // 3]
)

expect_failure(
    lambda: validator.validate(
        truncated,
        ValidationSpec(
            "mp4", expected_duration=6
        )
    )
)

print("[PASS] Truncated MP4 rejected")


video_only = root / "video-only.mp4"

engine.run([
    "-hide_banner", "-nostdin",
    "-loglevel", "error", "-n",
    "-i", str(fixtures / "video.mp4"),
    "-map", "0:v:0",
    "-c:v", "copy",
    "-an", str(video_only)
])

expect_failure(
    lambda: validator.validate(
        video_only,
        ValidationSpec("mp4")
    )
)

result = validator.validate(
    video_only,
    ValidationSpec(
        "mp4",
        require_audio=False,
        expected_duration=6
    )
)

assert result.info.video
assert not result.info.audio

print("[PASS] Explicit video-only validation")


cancel = threading.Event()
cancel.set()

expect_failure(
    lambda: validator.validate(
        fixtures / "audio.flac",
        ValidationSpec("flac"),
        cancel=cancel
    ),
    errors=(MediaProcessCancelled,)
)

print("[PASS] Cancellation propagated")


for path in root.glob("*.py"):
    ast.parse(
        path.read_text(encoding="utf-8-sig"),
        filename=str(path)
    )

print("[PASS] Python syntax")
print("[PASS] MEDIA VALIDATOR TESTS")