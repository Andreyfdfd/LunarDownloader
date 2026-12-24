import sys
import time
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtTest import QSignalSpy

from media_analysis import MediaAnalysis, CapabilityCache
from media_capabilities import parse_capabilities
from media_probe import ProbeError, ProbeCancelled


app = QCoreApplication(sys.argv)


def url(index):
    return f"https://www.youtube.com/watch?v={index:011d}"


def capabilities(index):
    identity = f"{index:011d}"

    return parse_capabilities({
        "id": identity,
        "title": f"Media {index}",
        "duration": 120,
        "formats": [
            {
                "format_id": "audio",
                "acodec": "opus",
                "vcodec": "none",
                "abr": 160
            },
            {
                "format_id": "video",
                "acodec": "none",
                "vcodec": "avc1",
                "height": 1080,
                "fps": 60
            },
            {
                "format_id": "combined",
                "acodec": "mp4a",
                "vcodec": "avc1",
                "height": 720
            }
        ]
    }, identity)


class FakeProbe:
    def __init__(self):
        self.calls = []
        self.fail_once = set()
        self.delay = 0.06

    def probe(self, source, cancel=None, timeout=60):
        index = int(source.rsplit("=", 1)[-1])
        self.calls.append(index)

        deadline = time.monotonic() + self.delay

        while time.monotonic() < deadline:
            if cancel.is_set():
                raise ProbeCancelled("Cancelled")
            time.sleep(0.002)

        if index in self.fail_once:
            self.fail_once.remove(index)
            raise ProbeError("Synthetic failure")

        return capabilities(index)


def wait(predicate, timeout=5):
    deadline = time.monotonic() + timeout

    while not predicate():
        app.processEvents()
        assert time.monotonic() < deadline, "Timeout"
        time.sleep(0.002)

    app.processEvents()


def pump(duration):
    deadline = time.monotonic() + duration

    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.002)


# Deterministic cache tests.
now = [0.0]
cache = CapabilityCache(
    capacity=3,
    ttl=10,
    clock=lambda: now[0]
)

for index in range(3):
    cache.put(url(index), capabilities(index))

assert cache.get(url(0)) is not None
cache.put(url(3), capabilities(3))
assert cache.get(url(1)) is None
assert len(cache.entries) == 3

now[0] = 11
assert cache.get(url(0)) is None
cache.put(url(4), capabilities(4))
assert len(cache.entries) == 1

print("[PASS] Cache capacity, LRU and TTL")

probe = FakeProbe()
analysis = MediaAnalysis(probe)
spy = QSignalSpy(analysis.changed)

heartbeats = []
heartbeat = QTimer()
heartbeat.setInterval(5)
heartbeat.timeout.connect(
    lambda: heartbeats.append(time.monotonic())
)
heartbeat.start()

try:
    analysis.select(url(1))
    assert analysis.busy
    assert not analysis.ready

    wait(lambda: analysis.ready)

    assert analysis.summary["maximumHeight"] == 1080
    assert analysis.summary["maximumAudioBitrate"] == 160
    assert analysis.summary["maximumFps"] == 60
    assert analysis.summary["streamCount"] == 3
    assert analysis.summary["separateStreams"]
    assert analysis.videoQualities == [
        "Лучшее доступное",
        "До 1080p",
        "До 720p"
    ]

    assert len(heartbeats) >= 2
    assert len(spy) >= 2

    print("[PASS] Async analysis and Qt event-loop activity")

    calls = len(probe.calls)
    analysis.select(url(1))
    pump(0.03)
    assert len(probe.calls) == calls

    analysis.reset()
    analysis.select(url(1))
    assert analysis.ready
    assert len(probe.calls) == calls

    print("[PASS] Repeated selection and cache hit")

    probe.delay = 0.15
    analysis.select(url(2))
    pump(0.02)

    for index in range(3, 103):
        analysis.select(url(index))

    wait(lambda: analysis.ready)

    assert analysis.summary["mediaId"] == f"{102:011d}"
    assert len(probe.calls) <= calls + 2

    print("[PASS] 100 rapid selections, latest request wins")

    analysis.select(url(103))
    pump(0.02)
    analysis.cancel()

    assert analysis.state == "cancelled"
    pump(0.2)

    assert analysis.state == "cancelled"
    assert not analysis.summary

    print("[PASS] Active cancellation and stale result rejection")

    probe.fail_once.add(104)
    analysis.select(url(104))

    wait(lambda: analysis.state == "error")
    assert analysis.error

    analysis.retry()
    wait(lambda: analysis.ready)

    assert analysis.summary["mediaId"] == f"{104:011d}"

    print("[PASS] Failure and explicit retry")

    analysis.select(url(105))
    pump(0.02)
    analysis.reset()

    assert analysis.state == "idle"
    pump(0.2)

    assert analysis.state == "idle"
    assert not analysis.summary

    print("[PASS] Reset rejects obsolete results")

    analysis.select("https://example.com/media")
    assert analysis.state == "error"
    assert not analysis.summary

    print("[PASS] Invalid URL rejected")

    meta = analysis.metaObject()

    for name in (
        "state", "error", "busy", "ready",
        "url", "summary", "videoQualities"
    ):
        index = meta.indexOfProperty(name)
        assert index >= 0
        assert meta.property(index).hasNotifySignal()

    print("[PASS] Qt property notification contracts")

    analysis.select(url(106))
    pump(0.02)
    analysis.shutdown()
    analysis.shutdown()

    print("[PASS] Active and repeated shutdown")

finally:
    heartbeat.stop()
    analysis.shutdown()
    sip.delete(analysis)

for _ in range(100):
    instance = MediaAnalysis(FakeProbe())
    instance.shutdown()
    sip.delete(instance)

print("[PASS] 100 QObject lifecycle cycles")

for path in Path(__file__).parent.glob("*.py"):
    compile(
        path.read_text(encoding="utf-8-sig"),
        str(path),
        "exec"
    )

print("[PASS] Python syntax")
print("[PASS] MEDIA ANALYSIS TESTS")