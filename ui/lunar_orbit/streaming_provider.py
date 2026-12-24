from dataclasses import dataclass
import json
import queue
import subprocess
import threading
import time

from youtube_provider import (
    YouTubeProvider, classify, parse_result,
    SearchError, SearchCancelled, MAX_LINE
)


MAX_RESULTS = 1000
QUEUE_CAPACITY = 64
MAX_STDERR = 65536
MAX_TOTAL_OUTPUT = 128 * 1024 * 1024


@dataclass(frozen=True)
class StreamSummary:
    requested: int
    received: int
    elapsed: float


class StreamingYouTubeProvider(YouTubeProvider):

    def _arguments(self, query, limit):
        kind, value = classify(query)

        target = (
            f"ytsearch{limit}:{value}"
            if kind == "query" else value
        )

        args = [
            self.executable,
            "--ignore-config",
            "--no-cache-dir",
            "--skip-download",
            "--no-playlist",
            "--dump-json",
            "--no-progress",
            "--encoding", "utf-8",
            "--socket-timeout", "10",
            "--retries", "0",
            "--extractor-retries", "0",
        ]

        if kind == "query":
            args.append("--flat-playlist")

        return args + ["--", target]

    def stream(
        self, query, on_batch, cancel=None,
        limit=20, batch_size=10,
        idle_timeout=40, total_timeout=None
    ):
        cancel = cancel or threading.Event()

        if cancel.is_set():
            raise SearchCancelled("Search cancelled")

        if not callable(on_batch):
            raise TypeError("on_batch must be callable")

        if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
            raise ValueError("Invalid result limit")

        if type(batch_size) is not int or not 1 <= batch_size <= 50:
            raise ValueError("Invalid batch size")

        if not 0 < idle_timeout <= 300:
            raise ValueError("Invalid idle timeout")

        if total_timeout is None:
            total_timeout = min(600, 40 + limit * 0.6)

        if not 0 < total_timeout <= 900:
            raise ValueError("Invalid total timeout")

        args = self._arguments(query, limit)

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        started = time.monotonic()

        process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            creationflags=flags
        )

        messages = queue.Queue(maxsize=QUEUE_CAPACITY)
        stop = threading.Event()
        stderr_buffer = bytearray()
        reader_failed = threading.Event()

        def publish(kind, payload=None):
            while not stop.is_set():
                try:
                    messages.put((kind, payload), timeout=0.05)
                    return
                except queue.Full:
                    continue

        def read_stdout():
            total = 0

            try:
                while not stop.is_set():
                    line = process.stdout.readline(MAX_LINE + 1)

                    if not line:
                        break

                    total += len(line)

                    if len(line) > MAX_LINE:
                        publish("error", "Provider line exceeds limit")
                        return

                    if total > MAX_TOTAL_OUTPUT:
                        publish("error", "Provider output exceeds limit")
                        return

                    publish("line", line)

            except Exception:
                reader_failed.set()

            finally:
                process.stdout.close()
                publish("eof")

        def read_stderr():
            try:
                while not stop.is_set():
                    chunk = process.stderr.read(4096)

                    if not chunk:
                        break

                    stderr_buffer.extend(chunk)

                    if len(stderr_buffer) > MAX_STDERR:
                        del stderr_buffer[:-MAX_STDERR]

            except Exception:
                reader_failed.set()

            finally:
                process.stderr.close()

        readers = [
            threading.Thread(target=read_stdout, daemon=True),
            threading.Thread(target=read_stderr, daemon=True)
        ]

        seen = set()
        batch = []
        last_activity = started
        last_flush = started

        def flush():
            nonlocal last_flush

            if batch:
                if cancel.is_set():
                    raise SearchCancelled("Search cancelled")

                on_batch(tuple(batch))
                batch.clear()

            last_flush = time.monotonic()

        try:
            for thread in readers:
                thread.start()

            while True:
                now = time.monotonic()

                if cancel.is_set():
                    raise SearchCancelled("Search cancelled")

                if reader_failed.is_set():
                    raise SearchError("Provider reader failed")

                if now - started >= total_timeout:
                    raise SearchError("Search total timeout")

                if now - last_activity >= idle_timeout:
                    raise SearchError("Search idle timeout")

                if batch and now - last_flush >= 0.15:
                    flush()

                try:
                    kind, payload = messages.get(timeout=0.05)
                except queue.Empty:
                    continue

                if kind == "error":
                    raise SearchError(payload)

                if kind == "eof":
                    break

                last_activity = time.monotonic()

                if not payload.strip():
                    continue

                try:
                    raw = json.loads(payload.decode("utf-8"))

                    if isinstance(raw, dict):
                        if not isinstance(raw.get("thumbnails"), list):
                            raw["thumbnails"] = []

                    item = parse_result(raw)

                except (UnicodeError, ValueError, TypeError):
                    raise SearchError("Invalid provider response")

                if item is None or item.id in seen:
                    continue

                if len(seen) >= limit:
                    raise SearchError("Provider exceeded result limit")

                seen.add(item.id)
                batch.append(item)

                if len(batch) >= batch_size:
                    flush()

            if cancel.is_set():
                raise SearchCancelled("Search cancelled")

            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                raise SearchError("Provider did not exit")

            if process.returncode != 0:
                raise SearchError("Provider returned an error")

            flush()

            return StreamSummary(
                requested=limit,
                received=len(seen),
                elapsed=time.monotonic() - started
            )

        finally:
            stop.set()

            if process.poll() is None:
                process.kill()

            process.wait(timeout=5)

            for thread in readers:
                if thread.ident is not None:
                    thread.join(2)

            if any(thread.is_alive() for thread in readers):
                raise SearchError("Provider reader shutdown failed")

    def search(self, query, cancel=None, limit=20, timeout=40):
        results = []

        self.stream(
            query,
            results.extend,
            cancel=cancel,
            limit=limit,
            idle_timeout=timeout
        )

        return results
