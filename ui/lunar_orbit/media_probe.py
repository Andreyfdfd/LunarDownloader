import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from urllib.parse import urlsplit, parse_qs

from youtube_provider import classify
from media_capabilities import parse_capabilities


MAX_STDOUT = 16 * 1024 * 1024
MAX_STDERR = 128 * 1024


class ProbeError(RuntimeError):
    pass


class SourceRefusal(ProbeError):
    """Only predefined messages may reach the UI."""


def explain_refusal(data):
    message = data.lower()
    for markers, reason in (
        ((b"private video", b"members-only", b"join this channel"), "Автор ограничил доступ к ролику."),
        ((b"sign in", b"login required"), "YouTube требует входа. Откройте ролик в браузере."),
        ((b"drm protected", b"drm-protected"), "Материал защищён DRM."),
        ((b"not available in your country", b"geo-restricted"), "В этом регионе ролик недоступен."),
        ((b"http error 429", b"too many requests"), "YouTube временно ограничил запросы."),
        ((b"http error 403",), "YouTube отклонил запрос (403)."),
        ((b"video unavailable", b"has been removed"), "Ролик удалён или недоступен."),
        ((b"timed out", b"getaddrinfo failed"), "Проверьте подключение к сети."),
    ):
        if any(marker in message for marker in markers):
            raise SourceRefusal(reason)


class ProbeCancelled(ProbeError):
    pass


class MediaProbe:
    def __init__(self, executable=None):
        executable = (
            executable
            or os.environ.get("LUNAR_YTDLP_PATH")
            or shutil.which("yt-dlp")
        )

        if not executable:
            raise ProbeError("yt-dlp not found")

        self.executable = Path(executable).resolve(strict=True)

        if not self.executable.is_file():
            raise ProbeError("Invalid yt-dlp executable")

    def arguments(self, url):
        kind, canonical = classify(url)

        if kind != "url":
            raise ProbeError("A media URL is required")

        media_id = parse_qs(
            urlsplit(canonical).query
        ).get("v", [""])[0]

        return media_id, [
            str(self.executable),
            "--ignore-config",
            "--no-cache-dir",
            "--skip-download",
            "--no-playlist",
            "--dump-single-json",
            "--no-progress",
            "--encoding", "utf-8",
            "--socket-timeout", "10",
            "--retries", "0",
            "--extractor-retries", "0",
            "--", canonical
        ]

    def probe(self, url, cancel=None, timeout=60, *, raw=False):
        if not 0 < timeout <= 120:
            raise ValueError("Invalid probe timeout")

        cancel = cancel or threading.Event()

        if cancel.is_set():
            raise ProbeCancelled("Cancelled")

        media_id, arguments = self.arguments(url)

        process = subprocess.Popen(
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            creationflags=getattr(
                subprocess, "CREATE_NO_WINDOW", 0
            )
        )

        output = bytearray()
        overflow = threading.Event()
        reader_error = threading.Event()
        diagnostics = bytearray()

        def drain_stdout():
            try:
                while True:
                    chunk = process.stdout.read(65536)

                    if not chunk:
                        break

                    if len(output) + len(chunk) > MAX_STDOUT:
                        overflow.set()
                        return

                    output.extend(chunk)
            except (OSError, ValueError):
                reader_error.set()

        def drain_stderr():
            try:
                while True:
                    chunk = process.stderr.read(8192)

                    if not chunk:
                        break

                    diagnostics.extend(chunk)

                    if len(diagnostics) > MAX_STDERR:
                        overflow.set()
                        return
            except (OSError, ValueError):
                reader_error.set()

        readers = [
            threading.Thread(target=drain_stdout, daemon=True),
            threading.Thread(target=drain_stderr, daemon=True)
        ]

        for reader in readers:
            reader.start()

        deadline = time.monotonic() + timeout

        try:
            while True:
                if cancel.is_set():
                    raise ProbeCancelled("Cancelled")

                if overflow.is_set():
                    raise ProbeError("Metadata output limit exceeded")

                if reader_error.is_set():
                    raise ProbeError("Metadata pipe failure")

                if time.monotonic() >= deadline:
                    raise ProbeError("Metadata request timed out")

                if (
                    process.poll() is not None
                    and not any(t.is_alive() for t in readers)
                ):
                    break

                time.sleep(0.05)

            if process.returncode != 0:
                explain_refusal(diagnostics)
                raise ProbeError("Source metadata unavailable")

            try:
                payload = json.loads(output.decode("utf-8"))
            except (ValueError, UnicodeError, RecursionError):
                raise ProbeError("Invalid source metadata") from None

            capabilities = parse_capabilities(payload, media_id)
            return payload if raw else capabilities

        finally:
            if process.poll() is None:
                process.kill()

            process.wait(timeout=5)

            for reader in readers:
                reader.join(timeout=2)

            if any(reader.is_alive() for reader in readers):
                raise ProbeError("Metadata reader did not terminate")

            process.stdout.close()
            process.stderr.close()