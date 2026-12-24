import sys
import threading
from pathlib import Path

from media_process import (
    MediaProcess,
    MediaProcessError,
    MediaProcessCancelled
)

engine = MediaProcess(Path(sys.executable).resolve())

def run(code, **kwargs):
    return engine.run(
        ["-I", "-B", "-X", "utf8", "-c", code],
        **kwargs
    )

def expect(error, action, message=None):
    try:
        action()
    except error as exc:
        if message is not None:
            assert message in str(exc), str(exc)
        return
    raise AssertionError(f"Expected {error.__name__}")


# Repeated fast process termination with an oversized line.
# The reader can set overflow after the main loop's initial
# check and immediately terminate.
for index in range(100):
    expect(
        MediaProcessError,
        lambda: run(
            "print('x'*20000)",
            on_progress=lambda event: None,
            timeout=10
        ),
        "Output limit exceeded"
    )

    if (index + 1) % 10 == 0:
        print(
            f"[PASS] Oversized line race: {index + 1}/100",
            flush=True
        )


# An oversized line after a valid progress event must
# also invalidate the entire process result.
for index in range(30):
    events = []

    expect(
        MediaProcessError,
        lambda: run(
            "print('out_time_us=1000000');"
            "print('progress=continue');"
            "print('x'*20000)",
            on_progress=events.append,
            timeout=10
        ),
        "Output limit exceeded"
    )

print("[PASS] Mixed valid and oversized output: 30/30")


# Cancellation during the terminal progress callback
# must never be reported as successful completion.
for index in range(30):
    cancel = threading.Event()

    def callback(event):
        cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: run(
            "print('out_time_us=1000000');"
            "print('progress=end')",
            on_progress=callback,
            cancel=cancel,
            timeout=10
        )
    )

print("[PASS] Terminal callback cancellation: 30/30")


# Valid short processes must still complete normally.
for index in range(50):
    events = []

    result = run(
        "print('out_time_us=1000000');"
        "print('progress=end')",
        on_progress=events.append,
        duration=1,
        timeout=10
    )

    assert result.returncode == 0
    assert len(events) == 1
    assert events[0].encoder_finished
    assert events[0].fraction < 1

print("[PASS] Valid terminal progress: 50/50")


assert not any(
    thread.name.startswith("lunar-media-")
    for thread in threading.enumerate()
)

print("[PASS] No leaked media reader threads")
print("[PASS] MEDIA PROCESS RACE REGRESSION")