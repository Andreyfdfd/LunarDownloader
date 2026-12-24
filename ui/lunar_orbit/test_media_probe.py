import json
import sys
import threading
import time
from pathlib import Path

from media_capabilities import (
    parse_capabilities,
    CapabilityError
)
from media_probe import (
    MediaProbe,
    ProbeError,
    ProbeCancelled
)

ID = "dQw4w9WgXcQ"
URL = f"https://www.youtube.com/watch?v={ID}"

PAYLOAD = {
    "id": ID,
    "title": "Synthetic media",
    "duration": 120,
    "formats": [
        {
            "format_id": "audio",
            "ext": "webm",
            "vcodec": "none",
            "acodec": "opus",
            "abr": 160,
            "asr": 48000,
            "filesize_approx": 2400000
        },
        {
            "format_id": "video1080",
            "ext": "mp4",
            "vcodec": "avc1",
            "acodec": "none",
            "width": 1920,
            "height": 1080,
            "fps": 60,
            "filesize": 10000000
        },
        {
            "format_id": "combined720",
            "ext": "mp4",
            "vcodec": "avc1",
            "acodec": "mp4a",
            "height": 720,
            "abr": 128
        },
        {
            "format_id": "protected",
            "vcodec": "av01",
            "acodec": "none",
            "height": 2160,
            "has_drm": True
        }
    ]
}


def expect_error(function, expected):
    try:
        function()
    except expected:
        return
    raise AssertionError("Expected exception was not raised")


def synthetic_tests():
    capabilities = parse_capabilities(PAYLOAD, ID)

    assert capabilities.audio_available
    assert capabilities.video_available
    assert capabilities.maximum_height == 1080
    assert capabilities.maximum_audio_bitrate == 160
    assert capabilities.separate_streams_available
    assert capabilities.resolutions == (1080, 720)

    assert capabilities.video_quality_options() == (
        "Лучшее доступное",
        "До 1080p",
        "До 720p"
    )

    assert len(capabilities.streams) == 3
    assert capabilities.streams[0].approximate_size
    assert not capabilities.streams[1].approximate_size

    print("[PASS] Stream characteristics and quality limits")

    audio_only = dict(PAYLOAD, formats=PAYLOAD["formats"][:1])
    audio = parse_capabilities(audio_only, ID)

    assert audio.audio_available
    assert not audio.video_available
    assert not audio.video_quality_options()

    print("[PASS] Audio-only material")

    malformed = dict(PAYLOAD, formats=[
        None,
        "invalid",
        {
            "format_id": "invalid-numbers",
            "acodec": "opus",
            "vcodec": "none",
            "abr": float("inf"),
            "asr": -1
        }
    ])

    result = parse_capabilities(malformed, ID)
    assert result.maximum_audio_bitrate is None
    assert result.streams[0].sample_rate is None

    print("[PASS] Malformed and non-finite numeric values")

    duplicate = dict(
        PAYLOAD,
        formats=PAYLOAD["formats"] * 2
    )

    assert len(parse_capabilities(duplicate, ID).streams) == 3

    for payload in (
        dict(PAYLOAD, id="wrong"),
        dict(PAYLOAD, formats=[]),
        dict(PAYLOAD, is_live=True),
        dict(PAYLOAD, formats=[PAYLOAD["formats"][-1]]),
        dict(PAYLOAD, formats=[None] * 2049)
    ):
        expect_error(
            lambda: parse_capabilities(payload, ID),
            CapabilityError
        )

    print("[PASS] Identity, duplicate and unsupported stream checks")

    class FixtureProbe(MediaProbe):
        def __init__(self, mode):
            super().__init__(sys.executable)
            self.mode = mode

        def arguments(self, url):
            if self.mode == "success":
                code = "print(" + repr(json.dumps(PAYLOAD)) + ")"
            elif self.mode == "malformed":
                code = "print('not json')"
            elif self.mode == "overflow":
                code = "print('x' * (17 * 1024 * 1024))"
            elif self.mode == "stderr":
                code = "import sys; sys.stderr.write('x' * 200000)"
            elif self.mode == "failure":
                code = "raise SystemExit(7)"
            else:
                code = "import time; time.sleep(30)"

            return ID, [
                str(self.executable), "-I", "-B", "-c", code
            ]

    assert FixtureProbe("success").probe(URL).maximum_height == 1080

    for mode in ("malformed", "overflow", "stderr", "failure"):
        expect_error(
            lambda: FixtureProbe(mode).probe(URL),
            ProbeError
        )
        print(f"[PASS] Process failure handling: {mode}")

    expect_error(
        lambda: FixtureProbe("slow").probe(URL, timeout=0.3),
        ProbeError
    )

    event = threading.Event()
    timer = threading.Timer(0.3, event.set)
    timer.start()

    try:
        expect_error(
            lambda: FixtureProbe("slow").probe(URL, cancel=event),
            ProbeCancelled
        )
    finally:
        timer.cancel()
        timer.join()

    print("[PASS] Timeout and active cancellation")

    event.set()
    expect_error(
        lambda: FixtureProbe("success").probe(URL, cancel=event),
        ProbeCancelled
    )

    print("[PASS] Pre-cancelled request")

    for path in Path(__file__).parent.glob("*.py"):
        compile(path.read_text(encoding="utf-8-sig"), str(path), "exec")

    print("[PASS] Python syntax")


def live_test():
    from youtube_provider import YouTubeProvider

    results = YouTubeProvider().search(
        "Bach Toccata and Fugue D minor",
        limit=3
    )

    assert results, "No live search results"

    probe = MediaProbe()

    for result in results:
        try:
            media = probe.probe(result.url, timeout=35)
        except (ProbeError, CapabilityError):
            continue

        assert media.media_id == result.id
        assert media.streams

        print("[PASS] Live metadata identity")
        print(f"Streams: {len(media.streams)}")
        print(f"Maximum video height: {media.maximum_height}")
        print(f"Maximum audio bitrate: {media.maximum_audio_bitrate}")
        print(f"Audio available: {media.audio_available}")
        print(f"Video available: {media.video_available}")
        print("[PASS] LIVE MEDIA PROBE")
        return

    raise RuntimeError("Live metadata unavailable for tested results")


if __name__ == "__main__":
    if "--network" in sys.argv:
        live_test()
    else:
        synthetic_tests()
        print("[PASS] MEDIA PROBE TESTS")