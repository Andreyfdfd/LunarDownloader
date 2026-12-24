import ast
import hashlib
import os
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from media_process import (
    MediaProcessError,
    MediaProcessCancelled
)

from media_validator import (
    MediaValidator,
    MediaValidationError,
    ValidationSpec
)

from media_storage import (
    MediaTransaction,
    MediaStorageError,
    find_recovery_candidates,
    check_name
)

root = Path(__file__).resolve().parent
fixtures = Path(sys.argv[3]).resolve(strict=True)

validator = MediaValidator(
    Path(sys.argv[1]),
    Path(sys.argv[2])
)

library = root / "test-library"
library.mkdir()

source = fixtures / "audio-320.mp3"

spec = ValidationSpec(
    "mp3",
    expected_duration=6,
    full_decode=True
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expect(errors, action):
    try:
        action()
    except errors:
        return
    raise AssertionError("Expected operation failure")


def prepare(filename, destination=library):
    tx = MediaTransaction(destination, filename)
    shutil.copyfile(source, tx.staging_path)
    return tx


source_hash = digest(source)

tx = prepare("track.mp3")
result = tx.publish(validator, spec)

assert result.path == library / "track.mp3"
assert result.fully_decoded
assert tx.state == "published"
assert digest(result.path) == source_hash
assert not tx.staging_directory.exists()

print("[PASS] Validated atomic publication")


expect(
    MediaStorageError,
    lambda: tx.publish(validator, spec)
)

expect(MediaStorageError, tx.abort)

print("[PASS] Repeated publication and post-commit abort rejected")


original = library / "collision.mp3"
original.write_bytes(b"existing-user-file")
original_hash = digest(original)

tx = prepare("collision.mp3")
result = tx.publish(validator, spec)

assert result.path.name == "collision (1).mp3"
assert digest(original) == original_hash
assert digest(result.path) == source_hash

print("[PASS] Existing destination preserved")


# Concurrent publication uses real validation and real rename.
concurrent_root = library / "concurrent"
concurrent_root.mkdir()

sentinel = concurrent_root / "same.mp3"
sentinel.write_bytes(b"original")
sentinel_hash = digest(sentinel)


def publish_one(index):
    tx = prepare("same.mp3", concurrent_root)
    result = tx.publish(validator, spec)
    assert digest(result.path) == source_hash
    return result.path


with ThreadPoolExecutor(max_workers=8) as pool:
    outputs = list(pool.map(publish_one, range(100)))

assert len(set(outputs)) == 100
assert len(list(concurrent_root.glob("*.mp3"))) == 101
assert digest(sentinel) == sentinel_hash
assert not find_recovery_candidates(concurrent_root)

print("[PASS] 100 concurrent filename conflicts")


tx = prepare("cancelled.mp3")
cancel = threading.Event()
cancel.set()

expect(
    MediaProcessCancelled,
    lambda: tx.publish(
        validator, spec, cancel=cancel
    )
)

assert tx.state == "aborted"
assert not (library / "cancelled.mp3").exists()
assert tx.staging_path.exists()

print("[PASS] Cancellation preserves isolated data")


tx = MediaTransaction(library, "invalid.mp3")
tx.staging_path.write_bytes(b"invalid media")

expect(
    (MediaValidationError, MediaProcessError),
    lambda: tx.publish(validator, spec)
)

assert tx.state == "aborted"
assert not (library / "invalid.mp3").exists()

print("[PASS] Invalid media cannot be published")


tx = prepare("structural.mp3")

expect(
    MediaStorageError,
    lambda: tx.publish(
        validator,
        ValidationSpec("mp3", full_decode=False)
    )
)

assert not (library / "structural.mp3").exists()
tx.abort()

print("[PASS] Structural-only validation cannot commit")


tx = prepare("denied.mp3")

with patch(
    "media_storage.os.rename",
    side_effect=PermissionError("Simulated access denial")
):
    expect(
        MediaStorageError,
        lambda: tx.publish(validator, spec)
    )

assert tx.state == "aborted"
assert tx.staging_path.exists()
assert not (library / "denied.mp3").exists()

print("[PASS] Publication access failure preserves data")


invalid_names = [
    "",
    ".",
    "..",
    "../escape.mp3",
    r"..\escape.mp3",
    r"C:\escape.mp3",
    "CON.mp3",
    "NUL.mp3",
    "AUX.mp3",
    "COM1.mp3",
    "LPT9.mp3",
    "COM¹.mp3",
    "CON .mp3",
    "track.mp3.",
    "track.mp3 ",
    "track:stream.mp3",
    "track?.mp3",
    "track\x00.mp3",
    "track\u202e.mp3",
    "x" * 200 + ".mp3"
]

for name in invalid_names:
    expect(
        MediaStorageError,
        lambda n=name: check_name(n)
    )

expect(
    MediaStorageError,
    lambda: MediaTransaction(
        Path("relative"), "track.mp3"
    )
)

expect(
    MediaStorageError,
    lambda: MediaTransaction(
        library, "unsupported.exe"
    )
)

print("[PASS] Unsafe paths and reserved names rejected")


tx = MediaTransaction(library, "hardlink.mp3")
os.link(source, tx.staging_path)

expect(
    MediaStorageError,
    lambda: tx.publish(validator, spec)
)

assert not (library / "hardlink.mp3").exists()

# Remove only the test-created hard link.
tx.staging_path.unlink()
tx.abort()

print("[PASS] Hard-linked payload rejected")


tx = prepare("Бах — Токката и фуга 月.mp3")
result = tx.publish(validator, spec)

assert result.path.exists()
assert digest(result.path) == source_hash

print("[PASS] Unicode publication")


with prepare("abandoned.mp3") as tx:
    abandoned = tx.staging_directory

assert tx.state == "aborted"
assert abandoned.exists()
assert not (library / "abandoned.mp3").exists()

candidates = find_recovery_candidates(library)

assert abandoned in candidates
assert all(path.parent == library for path in candidates)

print("[PASS] Abandoned staging discovery")


# Unexpected staging content must never be deleted.
tx = prepare("extra.mp3")
extra = tx.staging_directory / "preserve.txt"
extra.write_text("preserve", encoding="utf-8")

tx.abort()

assert extra.read_text(encoding="utf-8") == "preserve"
assert tx.staging_path.exists()

print("[PASS] Unknown staging data preserved")


# Simulate cancellation immediately before rename.
tx = prepare("late-cancel.mp3")
cancel = threading.Event()

real_fsync = os.fsync


def cancel_after_flush(fd):
    real_fsync(fd)
    cancel.set()


with patch(
    "media_storage.os.fsync",
    side_effect=cancel_after_flush
):
    expect(
        MediaProcessCancelled,
        lambda: tx.publish(
            validator, spec, cancel=cancel
        )
    )

assert not (library / "late-cancel.mp3").exists()

print("[PASS] Pre-commit cancellation")


# Cancellation after successful rename must not roll back
# a committed file.
tx = prepare("committed.mp3")
cancel = threading.Event()

real_rename = os.rename


def cancel_after_rename(src, dst):
    real_rename(src, dst)
    cancel.set()


with patch(
    "media_storage.os.rename",
    side_effect=cancel_after_rename
):
    result = tx.publish(
        validator, spec, cancel=cancel
    )

assert tx.state == "published"
assert result.path.exists()
assert digest(result.path) == source_hash

print("[PASS] Post-commit cancellation preserves result")


assert digest(source) == source_hash
assert digest(original) == original_hash
assert digest(sentinel) == sentinel_hash

print("[PASS] Original media and existing files preserved")


for path in root.glob("*.py"):
    ast.parse(
        path.read_text(encoding="utf-8-sig"),
        filename=str(path)
    )

print("[PASS] Python syntax")
print("[PASS] MEDIA STORAGE TESTS")