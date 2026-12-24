import ast
import hashlib
import sys
import threading
import time

from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from media_acquisition import (
    MediaAcquisition,
    AcquisitionRequest,
    AcquisitionError
)

from media_process import MediaProcessCancelled
from media_engine import MediaEngine, ConversionRequest

root = Path(__file__).resolve().parent
fixtures = Path(sys.argv[1]).resolve(strict=True)
ffmpeg = Path(sys.argv[2])
ffprobe = Path(sys.argv[3])

source = fixtures / "synthetic-source.mkv"
payload = source.read_bytes()
digest = hashlib.sha256(payload).hexdigest()

downloads = root / "acquired-media"
downloads.mkdir()

library = root / "test-library"
library.mkdir()

counts = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        counts[self.path] = counts.get(self.path, 0) + 1

        if self.path == "/retry" and counts[self.path] == 1:
            self.send_response(503)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if self.path == "/denied":
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/media")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        self.send_response(200)

        self.send_header(
            "Content-Type",
            "text/html" if self.path == "/html"
            else "video/x-matroska"
        )

        if self.path != "/unknown":
            length = (
                len(payload) + 100
                if self.path == "/truncated"
                else len(payload)
            )

            self.send_header(
                "Content-Length", str(length)
            )

        self.end_headers()

        try:
            if self.path == "/slow":
                for offset in range(0, len(payload), 4096):
                    self.wfile.write(
                        payload[offset:offset + 4096]
                    )
                    self.wfile.flush()
                    time.sleep(0.01)
            else:
                self.wfile.write(payload)

        except (
            BrokenPipeError,
            ConnectionResetError,
            ConnectionAbortedError
        ):
            pass


def expect(error, action):
    try:
        action()
    except error:
        return

    raise AssertionError(f"Expected {error.__name__}")


server = ThreadingHTTPServer(
    ("127.0.0.1", 0), Handler
)

server.daemon_threads = True

thread = threading.Thread(
    target=server.serve_forever,
    name="lunar-acquisition-test-server",
    daemon=True
)

thread.start()

try:
    base = f"http://127.0.0.1:{server.server_port}"

    client = MediaAcquisition(
        {"127.0.0.1"},
        test_loopback=True
    )

    request = AcquisitionRequest(
        url=base + "/media",
        destination=downloads,
        maximum_bytes=len(payload) + 1024,
        expected_bytes=len(payload),
        expected_sha256=digest,
        extension="mkv",
        authorized=True
    )

    events = []

    result = client.acquire(
        request,
        on_progress=events.append,
        timeout=30
    )

    assert result.path.read_bytes() == payload
    assert result.sha256 == digest
    assert result.size_bytes == len(payload)
    assert result.attempts == 1
    assert events
    assert events[-1].received_bytes == len(payload)
    assert events[-1].bytes_per_second > 0
    assert events[-1].fraction < 1

    print("[PASS] Real HTTP media transfer and SHA256")

    engine = MediaEngine(ffmpeg, ffprobe)

    converted = engine.convert(
        ConversionRequest(
            source=result.path,
            destination=library,
            filename="network-result.mp3",
            format="mp3",
            audio_bitrate=320
        )
    )

    assert converted.media.fully_decoded
    assert converted.media.path.exists()

    print("[PASS] Network acquisition to validated conversion")

    events = []

    result = client.acquire(
        replace(
            request,
            url=base + "/unknown",
            expected_bytes=None
        ),
        on_progress=events.append
    )

    assert result.sha256 == digest
    assert all(
        event.total_bytes is None
        and event.fraction is None
        for event in events
    )

    print("[PASS] Unknown content length")

    result = client.acquire(
        replace(request, url=base + "/retry"),
        retries=1
    )

    assert result.attempts == 2
    assert counts["/retry"] == 2
    assert result.sha256 == digest

    print("[PASS] Bounded transient retry")

    expect(
        AcquisitionError,
        lambda: client.acquire(
            replace(request, url=base + "/denied"),
            retries=2
        )
    )

    assert counts["/denied"] == 1

    print("[PASS] Access denial is not retried")

    for endpoint in (
        "/redirect",
        "/html",
        "/truncated"
    ):
        expect(
            AcquisitionError,
            lambda e=endpoint: client.acquire(
                replace(
                    request,
                    url=base + e,
                    expected_bytes=None
                ),
                retries=0
            )
        )

    print("[PASS] Redirect, HTML and truncated response rejected")

    expect(
        AcquisitionError,
        lambda: client.acquire(
            replace(
                request,
                maximum_bytes=1024,
                expected_bytes=None
            )
        )
    )

    expect(
        AcquisitionError,
        lambda: client.acquire(
            replace(
                request,
                url=base + "/unknown",
                maximum_bytes=1024,
                expected_bytes=None
            )
        )
    )

    print("[PASS] Declared and streaming size limits")

    expect(
        AcquisitionError,
        lambda: client.acquire(
            replace(
                request,
                expected_sha256="0" * 64
            )
        )
    )

    print("[PASS] Digest mismatch rejected")

    before = counts.get("/media", 0)

    expect(
        AcquisitionError,
        lambda: client.acquire(
            replace(request, authorized=False)
        )
    )

    assert counts.get("/media", 0) == before

    print("[PASS] Authorization gate before network request")

    for url in (
        "file:///C:/Windows/win.ini",
        "http://example.com/media",
        "http://127.0.0.1:80/media#fragment",
        "http://user:pass@127.0.0.1:80/media"
    ):
        expect(
            AcquisitionError,
            lambda u=url: client.acquire(
                replace(request, url=u)
            )
        )

    production = MediaAcquisition({"127.0.0.1"})

    expect(
        AcquisitionError,
        lambda: production.acquire(request)
    )

    print("[PASS] Host, scheme and credential restrictions")

    cancel = threading.Event()
    cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: client.acquire(
            request, cancel=cancel
        )
    )

    print("[PASS] Pre-cancelled acquisition")

    cancel = threading.Event()

    def cancel_progress(event):
        cancel.set()

    expect(
        MediaProcessCancelled,
        lambda: client.acquire(
            replace(request, url=base + "/slow"),
            cancel=cancel,
            on_progress=cancel_progress,
            retries=0
        )
    )

    print("[PASS] Active network cancellation")

    expect(
        AcquisitionError,
        lambda: client.acquire(
            replace(request, url=base + "/slow"),
            timeout=0.15,
            retries=0
        )
    )

    print("[PASS] Transfer deadline")

    assert hashlib.sha256(
        source.read_bytes()
    ).hexdigest() == digest

    print("[PASS] Original media integrity")

finally:
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)

assert not thread.is_alive()

for path in root.glob("*.py"):
    ast.parse(
        path.read_text(encoding="utf-8-sig"),
        filename=str(path)
    )

print("[PASS] Server lifecycle and Python syntax")
print("[PASS] MEDIA ACQUISITION TESTS")