import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QUrl

from media_config import (
    MediaConfiguration,
    AUDIO_FORMATS,
    VIDEO_FORMATS,
    AUDIO_QUALITIES,
    VIDEO_QUALITIES,
)

app = QCoreApplication(sys.argv)

config = MediaConfiguration()

assert config.mode == "audio"
assert config.format == "MP3"
assert config.quality == "320 kbps"

for format_name in AUDIO_FORMATS:
    config.setFormat(format_name)

    assert config.format == format_name
    assert config.quality in AUDIO_QUALITIES[format_name]

    for quality in config.qualities:
        config.setQuality(quality)
        assert config.quality == quality

print("[PASS] Audio format and quality compatibility")

config.setFormat("FLAC")
config.setMode("video")

assert config.format == "MP4"
assert config.quality == "До 1080p"

for format_name in VIDEO_FORMATS:
    config.setFormat(format_name)
    assert config.format == format_name

    for quality in VIDEO_QUALITIES:
        config.setQuality(quality)
        assert config.quality == quality

config.setFormat("MKV")
config.setQuality("До 720p")

config.setMode("audio")
assert config.format == "FLAC"

config.setMode("video")
assert config.format == "MKV"
assert config.quality == "До 720p"

print("[PASS] Separate audio/video preferences")

config.setMode("invalid")
config.setFormat("EXE")
config.setQuality("invalid")

assert config.mode == "video"
assert config.format == "MKV"
assert config.quality == "До 720p"

print("[PASS] Invalid settings rejected")

selected = {
    "title": "Synthetic media",
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
}

try:
    config.build_request(selected)
except ValueError:
    pass
else:
    raise AssertionError("Missing destination accepted")

# All filesystem tests stay inside the dedicated test workspace.
base = Path(__file__).resolve().parent

with tempfile.TemporaryDirectory(
    prefix="media-test-",
    dir=base
) as directory:

    path = Path(directory).resolve()

    config.setDestinationUrl(QUrl.fromLocalFile(str(path)))

    assert config.destination == str(path)
    assert not config.error

    request = config.build_request(selected)

    assert request.schema_version == 1
    assert request.mode == "video"
    assert request.format == "MKV"
    assert request.quality == "До 720p"
    assert request.destination == str(path)
    assert request.cover is False

    config.setDestinationUrl(
        QUrl("https://example.com/folder")
    )

    assert config.error
    assert config.destination == str(path)

    config.setMode("audio")
    config.setFormat("MP3")
    config.setQuality("192 kbps")
    config.setSampleRate("48000 Hz")
    config.setMetadata(False)
    config.setCover(False)

    request = config.build_request(selected)

    assert request.format == "MP3"
    assert request.quality == "192 kbps"
    assert request.sample_rate == "48000 Hz"
    assert request.metadata is False
    assert request.cover is False

    for invalid in (
        {},
        {"url": "https://example.com/video"},
        {"url": "not a URL"},
    ):
        try:
            config.build_request(invalid)
        except Exception:
            pass
        else:
            raise AssertionError("Invalid request accepted")

print("[PASS] Destination validation")
print("[PASS] Structured media request")
print("[PASS] MEDIA CONFIGURATION TESTS")