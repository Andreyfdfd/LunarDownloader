# Media Process Engine — R10.6.5b

## Purpose

Independent subprocess execution layer for Lunar media
conversion and validation.

## Implemented

- Absolute executable paths.
- Argument-vector execution without shell.
- Concurrent stdout and stderr draining.
- Bounded stdout and stderr retention.
- Bounded progress-message queue.
- FFmpeg machine-readable progress parsing.
- Processing speed and estimated remaining time.
- Cancellation and timeout.
- Nonzero exit rejection.
- Direct child-process cleanup.

## Progress semantics

Encoder completion does not mean that an output file
has been validated or committed. Processing progress
is capped below 100 percent.

Unknown duration produces indeterminate progress.
FFmpeg speed is a media processing multiplier, not
network transfer throughput.

## Validation

Synthetic subprocess tests and real FFmpeg tests.
No external media downloads.

## Limitations

This layer is synchronous for its caller and must
run outside the GUI thread.

Windows descendant-process containment is not yet
implemented. Only the directly owned process is
terminated by this layer.

Executable provenance, safe media arguments,
output validation, storage transactions and queue
integration require separate layers.

No new third-party dependencies are introduced.
Existing third-party licensing obligations remain.
## R10.6.5c.1 — terminal-state race correction

A regression run exposed a race between reader-thread
overflow notification and successful subprocess exit.

Terminal overflow, reader failure, cancellation and
timeout conditions are now checked again before returning
a successful result.

Regression coverage:
- 100 oversized-line termination scenarios.
- 30 mixed valid and oversized output scenarios.
- 30 terminal callback cancellation scenarios.
- 50 valid terminal progress scenarios.
- Three complete process-engine regression runs.

Direct child-process containment limitations remain.