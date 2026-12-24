"""Bounded subprocess execution for Lunar media operations."""

from dataclasses import dataclass
from pathlib import Path
import math
import os
import queue
import subprocess
import threading
import time


class MediaProcessError(RuntimeError):
    pass


class MediaProcessCancelled(MediaProcessError):
    pass


class MediaProcessTimeout(MediaProcessError):
    pass


@dataclass(frozen=True)
class MediaProgress:
    processed_seconds: float
    duration_seconds: float | None
    fraction: float | None
    speed: float | None
    eta_seconds: float | None
    bytes_written: int | None
    encoder_finished: bool


@dataclass(frozen=True)
class ProcessResult:
    returncode: int
    elapsed_seconds: float
    stdout: bytes
    stderr: bytes


def finite_number(value):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    return result if math.isfinite(result) else None


class ProgressParser:
    def __init__(self, duration=None):
        duration = finite_number(duration)

        self.duration = (
            duration if duration is not None and duration > 0
            else None
        )

        self._fields = {}
        self._processed = 0.0

    def feed(self, line):
        if "=" not in line:
            return None

        key, value = line.split("=", 1)

        if key in (
            "out_time_us",
            "speed",
            "total_size",
            "progress"
        ):
            self._fields[key] = value.strip()

        if key != "progress":
            return None

        if value.strip() not in ("continue", "end"):
            self._fields.clear()
            return None

        timestamp = finite_number(
            self._fields.get("out_time_us")
        )

        if timestamp is not None:
            self._processed = max(
                self._processed,
                max(0.0, timestamp / 1_000_000)
            )

        speed = finite_number(
            self._fields.get("speed", "").rstrip("x")
        )

        if speed is not None and speed <= 0:
            speed = None

        size = finite_number(
            self._fields.get("total_size")
        )

        size = (
            int(size)
            if size is not None and 0 <= size <= 2**63 - 1
            else None
        )

        fraction = None
        eta = None

        if self.duration is not None:
            fraction = min(
                0.999,
                self._processed / self.duration
            )

            if speed is not None:
                eta = max(
                    0.0,
                    self.duration - self._processed
                ) / speed

                if not math.isfinite(eta):
                    eta = None

        result = MediaProgress(
            processed_seconds=self._processed,
            duration_seconds=self.duration,
            fraction=fraction,
            speed=speed,
            eta_seconds=eta,
            bytes_written=size,
            encoder_finished=value.strip() == "end"
        )

        self._fields.clear()
        return result


class MediaProcess:
    MAX_STDOUT = 16 * 1024 * 1024
    MAX_STDERR = 128 * 1024
    MAX_LINE = 16 * 1024

    def __init__(self, executable):
        path = Path(executable)

        if not path.is_absolute():
            raise ValueError("Executable must be absolute")

        self.executable = path.resolve(strict=True)

        if not self.executable.is_file():
            raise ValueError("Invalid executable")

    def run(
        self,
        arguments,
        *,
        cancel=None,
        timeout=120,
        duration=None,
        on_progress=None,
        cwd=None
    ):
        timeout = finite_number(timeout)

        if timeout is None or not 0 < timeout <= 86400:
            raise ValueError("Invalid process timeout")

        if cancel is not None and cancel.is_set():
            raise MediaProcessCancelled("Cancelled")

        if isinstance(arguments, (str, bytes)):
            raise TypeError("Arguments must be a sequence")

        args = list(arguments)

        if not all(
            isinstance(arg, str) and "\x00" not in arg
            for arg in args
        ):
            raise ValueError("Invalid process argument")

        started = time.monotonic()
        stopped = threading.Event()
        overflow = threading.Event()
        reader_failed = threading.Event()

        messages = queue.Queue(maxsize=64)
        stdout_data = bytearray()
        stderr_data = bytearray()
        parser = ProgressParser(duration)

        flags = (
            subprocess.CREATE_NO_WINDOW
            if os.name == "nt" else 0
        )

        process = subprocess.Popen(
            [str(self.executable), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            cwd=cwd,
            creationflags=flags
        )

        def publish(data):
            while not stopped.is_set():
                try:
                    messages.put(data, timeout=0.05)
                    return
                except queue.Full:
                    continue

        def read_stdout():
            try:
                while not stopped.is_set():
                    if on_progress is None:
                        data = process.stdout.read(65536)
                    else:
                        data = process.stdout.readline(
                            self.MAX_LINE + 1
                        )

                    if not data:
                        break

                    if on_progress is not None:
                        if len(data) > self.MAX_LINE:
                            overflow.set()
                            break

                    publish(data)
            except Exception:
                reader_failed.set()

        def read_stderr():
            try:
                while not stopped.is_set():
                    data = process.stderr.read(8192)

                    if not data:
                        break

                    stderr_data.extend(data)

                    if len(stderr_data) > self.MAX_STDERR:
                        del stderr_data[:-self.MAX_STDERR]
            except Exception:
                reader_failed.set()

        threads = [
            threading.Thread(
                target=read_stdout,
                daemon=True,
                name="lunar-media-stdout"
            ),
            threading.Thread(
                target=read_stderr,
                daemon=True,
                name="lunar-media-stderr"
            )
        ]

        total_stdout = 0

        try:
            for thread in threads:
                thread.start()

            while True:
                if cancel is not None and cancel.is_set():
                    raise MediaProcessCancelled("Cancelled")

                if time.monotonic() - started > timeout:
                    raise MediaProcessTimeout("Process timeout")

                if overflow.is_set():
                    raise MediaProcessError("Output limit exceeded")

                if reader_failed.is_set():
                    raise MediaProcessError("Pipe reader failed")

                try:
                    data = messages.get(timeout=0.025)
                except queue.Empty:
                    if (
                        process.poll() is not None
                        and not threads[0].is_alive()
                        and not threads[1].is_alive()
                        and messages.empty()
                    ):
                        break
                    continue

                total_stdout += len(data)

                if total_stdout > self.MAX_STDOUT:
                    raise MediaProcessError(
                        "Stdout limit exceeded"
                    )

                if on_progress is None:
                    stdout_data.extend(data)
                else:
                    progress = parser.feed(
                        data.decode(
                            "utf-8", errors="replace"
                        ).strip()
                    )

                    if progress is not None:
                        on_progress(progress)

            code = process.wait(timeout=5)

            # Readers have completed. Recheck terminal conditions
            # before accepting successful process termination.
            if overflow.is_set():
                raise MediaProcessError("Output limit exceeded")

            if reader_failed.is_set():
                raise MediaProcessError("Pipe reader failed")

            if cancel is not None and cancel.is_set():
                raise MediaProcessCancelled("Cancelled")

            if time.monotonic() - started > timeout:
                raise MediaProcessTimeout("Process timeout")

            if code != 0:
                raise MediaProcessError(
                    f"Media process failed with exit code {code}"
                )

            return ProcessResult(
                returncode=code,
                elapsed_seconds=time.monotonic() - started,
                stdout=bytes(stdout_data),
                stderr=bytes(stderr_data)
            )

        finally:
            stopped.set()

            if process.poll() is None:
                process.kill()

            process.wait(timeout=5)

            for thread in threads:
                if thread.ident is not None:
                    thread.join(timeout=2)

            if any(thread.is_alive() for thread in threads):
                raise MediaProcessError(
                    "Media pipe cleanup incomplete"
                )

            process.stdout.close()
            process.stderr.close()