# Media Provider Integration — R10.6.5f.2

## Implemented

- Provider protocol and registry.
- Typed provider media and stream descriptions.
- Provider and media identity verification.
- Explicit authorization gate.
- Dedicated audio stream preference.
- Resolution-aware video stream selection.
- Combined and separate stream handling.
- Output settings validation before network activity.
- Selected URL policy validation before transfer.
- Aggregate successful-transfer size limit.
- Acquisition and conversion orchestration.
- Transfer and processing events.
- Cooperative cancellation through publication.
- Validated publication before completed state.

## Pipeline

Resolve -> Download -> Process -> Validate -> Complete

A completed event means the conversion engine has
successfully published validated media.

## Validation

Controlled loopback HTTP provider using real synthetic
media files, including separate audio and video inputs.

Existing acquisition and conversion regression suites
are repeated before installation.

## Limitations

This is a provider integration foundation, not a
production YouTube or Yandex Music download adapter.

Provider-specific authorization and permitted access
mechanisms must be established separately.

Stream metadata is trusted as a selection hint, not
proof of actual content. Final media validation remains
mandatory.

Selection uses resolution and reported audio bitrate.
It does not yet rank codec efficiency, HDR, frame rate
or exact source quality.

Transfer events are per stream. Aggregate progress
requires a queue/controller presentation policy.

The aggregate size limit counts successful acquired
payloads, not all retry traffic or retained partial data.

Provider resolution is cooperative and must honor
cancellation and timeout.

The pipeline currently uses acquisition's internal
request validation method. A public validation contract
should replace this coupling during API stabilization.

Completed and incomplete acquisition files are retained
pending an explicit recovery and retention policy.

No automatic deletion, external network requests,
new dependencies or UI changes are introduced.