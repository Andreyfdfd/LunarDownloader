# Media Probe — R10.6.4.3a

## Purpose

Metadata-only discovery of selected YouTube media.

The module does not download media, convert files,
install dependencies or change the accepted QML interface.

## Capabilities

- Immutable media and stream records.
- Audio/video codec discovery.
- Resolution and frame-rate discovery.
- Source audio bitrate and sample rate.
- Exact and estimated stream sizes.
- Combined and separate stream detection.
- DRM-marked formats excluded.
- Live and upcoming streams rejected.
- Media identity validation.
- Bounded metadata output.
- Timeout and cooperative cancellation.
- No shell execution.
- No persistent storage of stream URLs or raw metadata.

## Quality semantics

Video options are upper bounds, not guaranteed exact resolutions.
Output audio bitrate is not equivalent to source audio quality.
Transcoding to FLAC cannot restore lost source information.

## Validation

Synthetic parser and subprocess tests.
Live metadata discovery without media download.

## Remaining work

Asynchronous Qt integration.
Selection-generation isolation.
Bounded in-memory metadata cache.
Format-specific conversion planning.
Download authorization and source compliance.
Download engine and final file validation.

## Known limitations

Only the direct metadata subprocess is explicitly terminated.
Dependency executable provenance is not cryptographically pinned.
Reported source formats may become unavailable later.
No claim of actual media download availability is made.