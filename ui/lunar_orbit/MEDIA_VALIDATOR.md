# Media Validator — R10.6.5c.1

## Implemented

- Local regular-file inspection.
- Empty file, symbolic link, network path and reparse
  point rejection.
- Restricted FFmpeg input protocols and demuxers.
- Structured FFprobe metadata.
- Container, codec and stream validation.
- Duration, sample-rate and resolution restrictions.
- Attached pictures distinguished from video streams.
- Explicit video-only support.
- Optional full decoding.
- Cancellation and timeout propagation.
- Ordinary file identity change detection.

## Validation

Nine synthetic media outputs covering MP3, M4A,
Opus, FLAC, WAV, MP4, WebM and MKV.

Negative cases include malformed, empty, missing,
mislabeled and truncated media, incorrect duration,
resolution, sample rate and missing audio.

The initial validator tests passed, but the process
engine regression exposed a terminal-state race.
R10.6.5c.1 corrects that race and repeats validation
before installation.

## Limitations

This is not a native parser security sandbox.
File identity checks do not eliminate filesystem races.
Container aliases do not uniquely identify every variant.
Decoding does not prove semantic completeness or authenticity.
Full decoding increases processing time.
MP4 currently uses the H.264/AAC compatibility profile.

The storage transaction and conversion orchestration
remain separate implementation stages.

No UI changes or external downloads.
No new third-party dependencies.
Existing licensing obligations remain applicable.