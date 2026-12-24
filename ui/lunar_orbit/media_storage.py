"""Windows transactional storage for validated Lunar media."""

from dataclasses import dataclass
from pathlib import Path
import os
import re
import stat
import tempfile
import threading
import unicodedata

from media_process import MediaProcessCancelled
from media_validator import (
    MediaValidator,
    ValidationSpec,
    FORMATS,
    file_identity
)


class MediaStorageError(RuntimeError):
    pass


RESERVED = re.compile(
    r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|"
    r"CONIN\$|CONOUT\$)$",
    re.IGNORECASE
)

INVALID = frozenset('<>:"/\\|?*')


def check_name(name):
    if not isinstance(name, str) or not name:
        raise MediaStorageError("Invalid filename")

    if name in (".", "..") or name.endswith((" ", ".")):
        raise MediaStorageError("Unsafe filename")

    if any(
        char in INVALID
        or unicodedata.category(char) in ("Cc", "Cf", "Cs")
        for char in name
    ):
        raise MediaStorageError("Unsafe filename characters")

    if RESERVED.fullmatch(name.split(".", 1)[0].rstrip(" ")):
        raise MediaStorageError("Reserved Windows filename")

    if len(name.encode("utf-16-le")) // 2 > 180:
        raise MediaStorageError("Filename too long")

    return name


def check_path(path, directory=False):
    path = Path(path)

    if not path.is_absolute():
        raise MediaStorageError("Absolute path required")

    if str(path).startswith(("\\\\", "//")):
        raise MediaStorageError("Network paths not supported")

    if ".." in path.parts:
        raise MediaStorageError("Parent traversal rejected")

    try:
        for part in (path, *path.parents):
            details = part.lstat()

            if stat.S_ISLNK(details.st_mode):
                raise MediaStorageError("Symbolic link rejected")

            if getattr(
                details, "st_file_attributes", 0
            ) & getattr(
                stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400
            ):
                raise MediaStorageError("Reparse point rejected")

        details = path.stat()

        if directory:
            if not stat.S_ISDIR(details.st_mode):
                raise MediaStorageError("Directory required")
        else:
            if not stat.S_ISREG(details.st_mode):
                raise MediaStorageError("Regular file required")

            if details.st_nlink != 1:
                raise MediaStorageError("Hard-linked file rejected")

        return path.resolve(strict=True)

    except OSError as exc:
        raise MediaStorageError("Storage path unavailable") from exc


def directory_identity(path):
    details = path.stat()
    return details.st_dev, details.st_ino


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise MediaProcessCancelled("Cancelled")


@dataclass(frozen=True)
class PublishedMedia:
    path: Path
    size_bytes: int
    duration: float
    fully_decoded: bool


class MediaTransaction:
    MAX_COLLISIONS = 10000

    def __init__(self, destination, filename):
        if os.name != "nt":
            raise MediaStorageError(
                "Windows storage implementation required"
            )

        self._lock = threading.RLock()
        self._state = "open"

        self._destination = check_path(
            destination, directory=True
        )

        self._destination_identity = directory_identity(
            self._destination
        )

        self._filename = check_name(filename)
        self._format = Path(filename).suffix.lower().lstrip(".")

        if self._format not in FORMATS:
            raise MediaStorageError("Unsupported media extension")

        self._directory = Path(
            tempfile.mkdtemp(
                prefix=".lunar-stage-",
                dir=self._destination
            )
        )

        self._directory_identity = directory_identity(
            self._directory
        )

        self._payload = (
            self._directory / ("payload." + self._format)
        )

        self._published = None

    @property
    def state(self):
        with self._lock:
            return self._state

    @property
    def staging_path(self):
        return self._payload

    @property
    def staging_directory(self):
        return self._directory

    @property
    def published_path(self):
        with self._lock:
            return self._published

    def _check_directories(self):
        destination = check_path(
            self._destination, directory=True
        )

        directory = check_path(
            self._directory, directory=True
        )

        if destination != self._destination:
            raise MediaStorageError("Destination changed")

        if directory != self._directory:
            raise MediaStorageError("Staging directory changed")

        if directory.parent != destination:
            raise MediaStorageError("Staging boundary changed")

        if (
            directory_identity(destination)
            != self._destination_identity
        ):
            raise MediaStorageError("Destination identity changed")

        if (
            directory_identity(directory)
            != self._directory_identity
        ):
            raise MediaStorageError("Staging identity changed")

    def _cleanup_empty(self):
        # Never recursively delete user-controlled content.
        try:
            self._check_directories()
            self._directory.rmdir()
        except (OSError, MediaStorageError):
            pass

    def publish(
        self,
        validator,
        spec,
        *,
        cancel=None,
        timeout=120
    ):
        with self._lock:
            if self._state != "open":
                raise MediaStorageError("Transaction is not open")

            if not isinstance(validator, MediaValidator):
                raise TypeError("MediaValidator required")

            if not isinstance(spec, ValidationSpec):
                raise TypeError("ValidationSpec required")

            if spec.format.lower() != self._format:
                raise MediaStorageError("Validation format mismatch")

            if spec.full_decode is not True:
                raise MediaStorageError(
                    "Full decoding required for publication"
                )

            self._state = "validating"

            try:
                check_cancel(cancel)
                self._check_directories()

                payload = check_path(self._payload)

                if payload.parent != self._directory:
                    raise MediaStorageError("Payload escaped staging")

                before = file_identity(payload)

                result = validator.validate(
                    payload,
                    spec,
                    cancel=cancel,
                    timeout=timeout
                )

                if not result.fully_decoded:
                    raise MediaStorageError(
                        "Incomplete media validation"
                    )

                if result.info.path != payload:
                    raise MediaStorageError(
                        "Validation identity mismatch"
                    )

                self._check_directories()
                check_path(payload)

                if file_identity(payload) != before:
                    raise MediaStorageError(
                        "Payload changed during validation"
                    )

                # Flush completed output before publication.
                with payload.open("r+b") as handle:
                    handle.flush()
                    os.fsync(handle.fileno())

                if file_identity(payload) != before:
                    raise MediaStorageError(
                        "Payload changed before publication"
                    )

                stem = Path(self._filename).stem
                suffix = Path(self._filename).suffix

                for index in range(self.MAX_COLLISIONS):
                    check_cancel(cancel)
                    self._check_directories()

                    name = (
                        self._filename
                        if index == 0
                        else f"{stem} ({index}){suffix}"
                    )

                    target = self._destination / check_name(name)

                    try:
                        # Windows rename fails if target exists.
                        # Never use replace() here.
                        os.rename(payload, target)
                    except FileExistsError:
                        continue
                    except OSError as exc:
                        raise MediaStorageError(
                            "Media publication failed"
                        ) from exc

                    # Rename is the commit point.
                    # Cancellation after this point must not
                    # delete the successfully published file.
                    self._published = target
                    self._state = "published"

                    published = PublishedMedia(
                        path=target,
                        size_bytes=result.info.size_bytes,
                        duration=result.info.duration,
                        fully_decoded=True
                    )

                    self._cleanup_empty()
                    return published

                raise MediaStorageError(
                    "Filename collision limit exceeded"
                )

            except BaseException:
                if self._state != "published":
                    self._state = "aborted"
                raise

    def abort(self):
        with self._lock:
            if self._state == "published":
                raise MediaStorageError(
                    "Published transaction cannot be aborted"
                )

            self._state = "aborted"

            # Retain incomplete data for explicit recovery.
            # Do not delete unknown files or user data.
            self._cleanup_empty()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self.state != "published":
            self.abort()
        return False


def find_recovery_candidates(destination):
    """Read-only discovery; never resume or delete automatically."""

    root = check_path(destination, directory=True)
    candidates = []

    for entry in root.iterdir():
        if not entry.name.startswith(".lunar-stage-"):
            continue

        try:
            candidate = check_path(entry, directory=True)
        except MediaStorageError:
            continue

        if candidate.parent == root:
            candidates.append(candidate)

    return tuple(sorted(candidates))