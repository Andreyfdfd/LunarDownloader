import ast
import sys
import threading
import time
from pathlib import Path

from streaming_provider import StreamingYouTubeProvider
from youtube_provider import SearchError, SearchCancelled

BASE = Path(__file__).resolve().parent

for path in BASE.glob("*.py"):
    ast.parse(path.read_text(encoding="utf-8-sig"))

print("[PASS] Python syntax")


class SyntheticProvider(StreamingYouTubeProvider):
    def __init__(self, mode="normal"):
        super().__init__(sys.executable)
        self.mode = mode

    def _arguments(self, query, limit):
        code = """
import json, sys, time
mode = sys.argv[1]
count = int(sys.argv[2])

if mode == "idle":
    time.sleep(10)

if mode == "oversized":
    print("x" * 600000, flush=True)
    sys.exit(0)

if mode == "malformed":
    print("{invalid", flush=True)
    sys.exit(0)

if mode == "stderr":
    sys.stderr.write("x" * 2000000)
    sys.stderr.flush()

for i in range(count):
    item = {
        "id": f"{i:011d}",
        "title": f"Track {i}",
        "channel": "Synthetic",
        "duration": 120,
        "thumbnails": 123
    }

    print(json.dumps(item), flush=True)

    if mode == "duplicate":
        print(json.dumps(item), flush=True)

    if mode == "slow":
        time.sleep(0.01)

if mode == "error":
    sys.exit(7)
"""

        return [
            sys.executable, "-I", "-B", "-u",
            "-c", code, self.mode, str(limit)
        ]


for limit in (20, 50, 100, 500, 1000):
    results = []
    sizes = []

    def collect(batch):
        sizes.append(len(batch))
        results.extend(batch)

    summary = SyntheticProvider().stream(
        "test", collect, limit=limit
    )

    assert summary.received == limit
    assert len(results) == limit
    assert len({x.id for x in results}) == limit
    assert max(sizes) <= 10

    print(f"[PASS] Streaming {limit} results")


items = SyntheticProvider("duplicate").search(
    "test", limit=100
)

assert len(items) == 100
print("[PASS] Duplicate filtering")


items = SyntheticProvider("stderr").search(
    "test", limit=20
)

assert len(items) == 20
print("[PASS] Bounded stderr and concurrent pipe draining")


received = []
event = threading.Event()

def cancel_after_batch(batch):
    received.extend(batch)
    event.set()

try:
    SyntheticProvider("slow").stream(
        "test", cancel_after_batch,
        cancel=event, limit=100
    )
    raise AssertionError("Cancellation ignored")
except SearchCancelled:
    pass

assert 0 < len(received) < 100
print("[PASS] Cancellation preserves delivered batches")


for mode in ("oversized", "malformed", "error", "idle"):
    try:
        SyntheticProvider(mode).stream(
            "test", lambda batch: None,
            limit=20, idle_timeout=0.5
        )
        raise AssertionError(f"Failure ignored: {mode}")
    except SearchError:
        pass

    print(f"[PASS] Failure handling: {mode}")


for invalid in (0, -1, 1001, True, 1.5):
    try:
        SyntheticProvider().stream(
            "test", lambda batch: None, limit=invalid
        )
        raise AssertionError("Invalid limit accepted")
    except ValueError:
        pass

print("[PASS] Limit validation")


received = []
started = time.monotonic()
first_batch = []

def record(batch):
    if not first_batch:
        first_batch.append(time.monotonic() - started)
    received.extend(batch)

summary = SyntheticProvider("slow").stream(
    "test", record, limit=100
)

assert len(received) == 100
assert first_batch[0] < summary.elapsed

print(
    f"[PASS] First batch {first_batch[0]:.3f}s; "
    f"completion {summary.elapsed:.3f}s"
)

print("[PASS] STREAMING PROVIDER TESTS")
