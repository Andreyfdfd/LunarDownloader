import ast
import sys
import time
import threading
from pathlib import Path

from media_process import (
    MediaProcess,
    MediaProcessError,
    MediaProcessCancelled,
    MediaProcessTimeout,
    ProgressParser
)

root = Path(__file__).resolve().parent
ffmpeg = Path(sys.argv[1]).resolve(strict=True)

python = MediaProcess(Path(sys.executable).resolve())

def expect(error, action):
    try:
        action()
    except error:
        return
    raise AssertionError(f"Expected {error.__name__}")


def run_code(code, **kwargs):
    return python.run(
        ["-I", "-B", "-X", "utf8", "-c", code],
        **kwargs
    )


parser = ProgressParser(100)

assert parser.feed("out_time_us=25000000") is None
assert parser.feed("speed=2.5x") is None
assert parser.feed("total_size=1024") is None

event = parser.feed("progress=continue")

assert event.fraction == 0.25
assert event.speed == 2.5
assert event.eta_seconds == 30
assert event.bytes_written == 1024

parser.feed("out_time_us=100000000")
event = parser.feed("progress=end")

assert event.encoder_finished
assert event.fraction < 1

parser.feed("out_time_us=100")
event = parser.feed("progress=continue")

assert event.processed_seconds == 100

parser.feed("speed=NaNx")
parser.feed("total_size=inf")
event = parser.feed("progress=continue")

assert event.speed is None
assert event.bytes_written is None

unknown = ProgressParser()
unknown.feed("out_time_us=1000000")
event = unknown.feed("progress=continue")

assert event.fraction is None
assert event.eta_seconds is None

print("[PASS] Progress, speed, ETA and malformed values")


result = run_code("print('lunar-process-test')")

assert result.returncode == 0
assert result.stdout.strip() == b"lunar-process-test"

print("[PASS] Successful subprocess execution")


result = run_code(
    "import sys;"
    "sys.stderr.buffer.write(b'x'*1000000);"
    "sys.stdout.buffer.write(b'y'*1000000)"
)

assert len(result.stdout) == 1000000
assert len(result.stderr) == MediaProcess.MAX_STDERR

print("[PASS] Concurrent pipe draining and stderr bounds")


expect(
    MediaProcessError,
    lambda: run_code("raise SystemExit(7)")
)

print("[PASS] Nonzero exit rejected")


expect(
    MediaProcessError,
    lambda: run_code(
        "import sys;"
        "sys.stdout.buffer.write(b'x'*(17*1024*1024))"
    )
)

print("[PASS] Stdout overflow rejected")


expect(
    MediaProcessError,
    lambda: run_code(
        "print('x'*20000)",
        on_progress=lambda event: None
    )
)

print("[PASS] Oversized progress line rejected")


expect(
    MediaProcessTimeout,
    lambda: run_code(
        "import time;time.sleep(30)",
        timeout=0.3
    )
)

print("[PASS] Process timeout")


cancel = threading.Event()
cancel.set()

expect(
    MediaProcessCancelled,
    lambda: run_code("print('unexpected')", cancel=cancel)
)

print("[PASS] Pre-cancelled operation")


cancel = threading.Event()
trigger = threading.Timer(0.4, cancel.set)
trigger.start()

started = time.monotonic()

try:
    expect(
        MediaProcessCancelled,
        lambda: run_code(
            "import time;time.sleep(30)",
            cancel=cancel
        )
    )
finally:
    trigger.cancel()
    trigger.join()

assert time.monotonic() - started < 5

print("[PASS] Active cancellation")


engine = MediaProcess(ffmpeg)
events = []

result = engine.run(
    [
        "-hide_banner",
        "-nostdin",
        "-loglevel", "error",
        "-progress", "pipe:1",
        "-nostats",
        "-f", "lavfi",
        "-i", "sine=frequency=440:sample_rate=48000",
        "-t", "3",
        "-c:a", "pcm_s16le",
        "-f", "null", "-"
    ],
    duration=3,
    on_progress=events.append,
    timeout=30
)

assert result.returncode == 0
assert events
assert events[-1].encoder_finished
assert events[-1].processed_seconds >= 2.9
assert all(
    event.fraction is not None
    and 0 <= event.fraction < 1
    for event in events
)

assert all(
    first.processed_seconds <= second.processed_seconds
    for first, second in zip(events, events[1:])
)

print("[PASS] Real FFmpeg progress events")


cancel = threading.Event()
trigger = threading.Timer(0.6, cancel.set)
trigger.start()

try:
    expect(
        MediaProcessCancelled,
        lambda: engine.run(
            [
                "-hide_banner",
                "-nostdin",
                "-loglevel", "error",
                "-re",
                "-f", "lavfi",
                "-i", "sine=frequency=440",
                "-t", "30",
                "-f", "null", "-"
            ],
            cancel=cancel,
            timeout=10
        )
    )
finally:
    trigger.cancel()
    trigger.join()

print("[PASS] Real FFmpeg cancellation")


for index in range(20):
    result = run_code("print('ok')")
    assert result.stdout.strip() == b"ok"

assert not any(
    thread.name.startswith("lunar-media-")
    for thread in threading.enumerate()
)

print("[PASS] 20 process lifecycle cycles")


for path in root.glob("*.py"):
    ast.parse(
        path.read_text(encoding="utf-8"),
        filename=str(path)
    )

print("[PASS] Python syntax")
print("[PASS] MEDIA PROCESS ENGINE")