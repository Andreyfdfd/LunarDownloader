"""Bounded direct media acquisition for Lunar Downloader."""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import (
    Request,
    build_opener,
    ProxyHandler,
    HTTPRedirectHandler
)
from urllib.error import HTTPError, URLError

import hashlib
import http.client
import math
import os
import re
import tempfile
import time

from media_storage import check_path, check_cancel
from media_process import MediaProcessCancelled


class AcquisitionError(RuntimeError):
    pass


class TransientAcquisitionError(AcquisitionError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req, fp, code, msg, headers, newurl
    ):
        return None


@dataclass(frozen=True)
class AcquisitionRequest:
    url: str
    destination: Path
    maximum_bytes: int
    authorized: bool = False
    expected_bytes: int | None = None
    expected_sha256: str | None = None
    extension: str = "mkv"


@dataclass(frozen=True)
class AcquisitionProgress:
    received_bytes: int
    total_bytes: int | None
    bytes_per_second: float
    eta_seconds: float | None
    fraction: float | None
    attempt: int


@dataclass(frozen=True)
class AcquisitionResult:
    path: Path
    size_bytes: int
    sha256: str
    elapsed_seconds: float
    attempts: int


EXTENSIONS = frozenset({
    "mp3", "m4a", "opus", "flac",
    "wav", "mp4", "webm", "mkv"
})

MEDIA_TYPES = frozenset({
    "application/octet-stream",
    "application/ogg"
})

RETRY_CODES = frozenset({
    408, 500, 502, 503, 504
})


class MediaAcquisition:
    CHUNK_SIZE = 64 * 1024

    def __init__(
        self,
        allowed_hosts,
        *,
        test_loopback=False
    ):
        self.allowed_hosts = frozenset(
            host.lower() for host in allowed_hosts
        )

        if not self.allowed_hosts:
            raise AcquisitionError("Host allowlist required")

        self.test_loopback = test_loopback

        # Do not inherit system proxy settings.
        # Redirects require explicit provider handling.
        self.opener = build_opener(
            ProxyHandler({}),
            NoRedirect()
        )

    def _validate_url(self, url):
        if (
            not isinstance(url, str)
            or not 1 <= len(url) <= 8192
            or any(ord(char) <= 32 for char in url)
            or "\\" in url
        ):
            raise AcquisitionError("Invalid media URL")

        try:
            parsed = urlsplit(url)
            host = parsed.hostname
            port = parsed.port
        except ValueError as exc:
            raise AcquisitionError("Invalid media URL") from exc

        if (
            not host
            or host.lower() not in self.allowed_hosts
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            raise AcquisitionError("URL rejected by source policy")

        if self.test_loopback:
            if (
                parsed.scheme != "http"
                or host != "127.0.0.1"
                or port is None
            ):
                raise AcquisitionError(
                    "Test mode requires explicit loopback URL"
                )
        else:
            if (
                parsed.scheme != "https"
                or port not in (None, 443)
            ):
                raise AcquisitionError(
                    "HTTPS media URL required"
                )

    def _validate_request(self, request):
        if not isinstance(request, AcquisitionRequest):
            raise TypeError("AcquisitionRequest required")

        if request.authorized is not True:
            raise AcquisitionError(
                "Source authorization required"
            )

        self._validate_url(request.url)

        if request.extension not in EXTENSIONS:
            raise AcquisitionError("Unsupported extension")

        if (
            type(request.maximum_bytes) is not int
            or not 1 <= request.maximum_bytes <= 100 * 1024**3
        ):
            raise AcquisitionError("Invalid size limit")

        if request.expected_bytes is not None and (
            type(request.expected_bytes) is not int
            or not 1 <= request.expected_bytes
            <= request.maximum_bytes
        ):
            raise AcquisitionError("Invalid expected size")

        if request.expected_sha256 is not None and (
            not isinstance(request.expected_sha256, str)
            or not re.fullmatch(
                r"[a-fA-F0-9]{64}",
                request.expected_sha256
            )
        ):
            raise AcquisitionError("Invalid expected digest")

    def acquire(
        self,
        request,
        *,
        cancel=None,
        on_progress=None,
        timeout=3600,
        socket_timeout=5,
        retries=1
    ):
        self._validate_request(request)
        check_cancel(cancel)

        if (
            type(timeout) not in (int, float)
            or not math.isfinite(timeout)
            or not 0 < timeout <= 86400
        ):
            raise AcquisitionError("Invalid timeout")

        if (
            type(socket_timeout) not in (int, float)
            or not math.isfinite(socket_timeout)
            or not 0 < socket_timeout <= 30
        ):
            raise AcquisitionError("Invalid socket timeout")

        if type(retries) is not int or not 0 <= retries <= 2:
            raise AcquisitionError("Invalid retry count")

        destination = check_path(
            request.destination,
            directory=True
        )

        started = time.monotonic()
        deadline = started + timeout

        def check_deadline():
            check_cancel(cancel)

            remaining = deadline - time.monotonic()

            if remaining <= 0:
                raise AcquisitionError(
                    "Acquisition deadline exceeded"
                )

            return remaining

        for attempt in range(1, retries + 2):
            check_deadline()

            directory = Path(
                tempfile.mkdtemp(
                    prefix=".lunar-acquisition-",
                    dir=destination
                )
            )

            output = directory / (
                "source." + request.extension
            )

            try:
                size, digest = self._transfer(
                    request,
                    output,
                    attempt,
                    started,
                    check_deadline,
                    socket_timeout,
                    on_progress
                )

                check_deadline()

                return AcquisitionResult(
                    path=output,
                    size_bytes=size,
                    sha256=digest,
                    elapsed_seconds=(
                        time.monotonic() - started
                    ),
                    attempts=attempt
                )

            except TransientAcquisitionError:
                if attempt > retries:
                    raise

                # Partial files remain isolated.
                # Never append to an unverified partial file.
                until = time.monotonic() + 0.25 * attempt

                while time.monotonic() < until:
                    check_deadline()
                    time.sleep(0.05)

        raise AcquisitionError("Acquisition failed")

    def _transfer(
        self,
        request,
        output,
        attempt,
        started,
        check_deadline,
        socket_timeout,
        on_progress
    ):
        http_request = Request(
            request.url,
            headers={
                "User-Agent": "LunarDownloader/1.0",
                "Accept": "audio/*, video/*, application/octet-stream",
                "Accept-Encoding": "identity"
            },
            method="GET"
        )

        try:
            response = self.opener.open(
                http_request,
                timeout=min(
                    socket_timeout,
                    check_deadline()
                )
            )
        except HTTPError as exc:
            code = exc.code
            exc.close()

            if code in RETRY_CODES:
                raise TransientAcquisitionError(
                    f"Temporary HTTP error: {code}"
                ) from None

            raise AcquisitionError(
                f"HTTP request rejected: {code}"
            ) from None

        except (URLError, TimeoutError, OSError):
            raise TransientAcquisitionError(
                "Network connection failed"
            ) from None

        with response:
            if response.status != 200:
                raise AcquisitionError(
                    "Unexpected HTTP response status"
                )

            content_type = response.headers.get_content_type()

            if not (
                content_type.startswith(("audio/", "video/"))
                or content_type in MEDIA_TYPES
            ):
                raise AcquisitionError(
                    "Unexpected response content type"
                )

            encoding = response.headers.get(
                "Content-Encoding", "identity"
            ).lower()

            if encoding != "identity":
                raise AcquisitionError(
                    "Encoded HTTP response rejected"
                )

            lengths = response.headers.get_all(
                "Content-Length", []
            )

            total = None

            if lengths:
                if (
                    len(lengths) != 1
                    or not re.fullmatch(
                        r"[0-9]{1,15}", lengths[0]
                    )
                ):
                    raise AcquisitionError(
                        "Invalid response length"
                    )

                total = int(lengths[0])

                if not 1 <= total <= request.maximum_bytes:
                    raise AcquisitionError(
                        "Response exceeds allowed size"
                    )

            if (
                request.expected_bytes is not None
                and total is not None
                and total != request.expected_bytes
            ):
                raise AcquisitionError(
                    "Unexpected response size"
                )

            received = 0
            digest = hashlib.sha256()
            transfer_started = time.monotonic()
            last_event = 0.0

            def emit():
                if on_progress is None:
                    return

                elapsed = max(
                    0.001,
                    time.monotonic() - transfer_started
                )

                speed = received / elapsed

                eta = (
                    max(0, total - received) / speed
                    if total is not None and speed > 0
                    else None
                )

                fraction = (
                    min(0.999, received / total)
                    if total is not None
                    else None
                )

                on_progress(
                    AcquisitionProgress(
                        received_bytes=received,
                        total_bytes=total,
                        bytes_per_second=speed,
                        eta_seconds=eta,
                        fraction=fraction,
                        attempt=attempt
                    )
                )

            with output.open("xb") as handle:
                while True:
                    check_deadline()

                    try:
                        chunk = response.read1(
                            self.CHUNK_SIZE
                        )
                    except (
                        OSError,
                        http.client.HTTPException
                    ):
                        raise TransientAcquisitionError(
                            "Media transfer interrupted"
                        ) from None

                    if not chunk:
                        break

                    received += len(chunk)

                    if received > request.maximum_bytes:
                        raise AcquisitionError(
                            "Transfer size limit exceeded"
                        )

                    if total is not None and received > total:
                        raise AcquisitionError(
                            "Response length exceeded"
                        )

                    if (
                        request.expected_bytes is not None
                        and received > request.expected_bytes
                    ):
                        raise AcquisitionError(
                            "Expected size exceeded"
                        )

                    handle.write(chunk)
                    digest.update(chunk)

                    now = time.monotonic()

                    if now - last_event >= 0.15:
                        emit()
                        last_event = now

                check_deadline()

                if received <= 0:
                    raise AcquisitionError(
                        "Empty media response"
                    )

                if total is not None and received != total:
                    raise TransientAcquisitionError(
                        "Incomplete media response"
                    )

                if (
                    request.expected_bytes is not None
                    and received != request.expected_bytes
                ):
                    raise AcquisitionError(
                        "Downloaded size mismatch"
                    )

                actual_digest = digest.hexdigest()

                if (
                    request.expected_sha256 is not None
                    and actual_digest
                    != request.expected_sha256.lower()
                ):
                    raise AcquisitionError(
                        "Downloaded digest mismatch"
                    )

                handle.flush()
                os.fsync(handle.fileno())

                emit()
                check_deadline()

            return received, actual_digest