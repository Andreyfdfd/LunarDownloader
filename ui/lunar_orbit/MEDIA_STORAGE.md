# Media Storage — R10.6.5d

## Purpose

Transactional publication of fully validated local media.

## Implemented

- Unique staging directory per operation.
- Staging on the destination volume.
- Absolute local path validation.
- Reserved Windows filename rejection.
- Symbolic link and reparse point rejection.
- Hard-linked payload rejection.
- Full media validation before publication.
- File identity checks.
- Output flush before commit.
- Windows rename without destination replacement.
- Collision-resistant filename allocation.
- Explicit transaction states.
- Cancellation before commit.
- Preservation of committed files after cancellation.
- Read-only discovery of abandoned staging directories.

## Commit semantics

Successful rename is the publication commit point.

An operation cancelled before commit must not publish
its output. Cancellation after commit must not delete
the published file.

Existing destination files are never replaced.

## Recovery

Incomplete payloads remain in isolated staging directories.
Recovery discovery is read-only. No automatic deletion,
resumption or publication is implemented.

Only empty owned staging directories may be removed.

## Validation

Tests cover actual FFmpeg validation, concurrent filename
conflicts, invalid media, Unicode, hard links, cancellation,
repeated publication and simulated access failure.

## Limitations

Windows-only implementation.

Path and identity checks do not eliminate adversarial
filesystem races. Staging directories are not an OS
security sandbox.

Atomic rename does not guarantee persistence through
every possible power failure or storage-device failure.

Recovery discovery does not establish ownership or
validate a previous operation's metadata.

Incomplete files require a future explicit recovery and
retention policy. No automatic cleanup of nonempty
staging directories is permitted.

No UI or network integration is introduced.
No new third-party dependencies are required.
Existing licensing obligations remain applicable.