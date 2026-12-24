# Media Conversion Engine — R10.6.5e

## Purpose

Provider-independent local conversion orchestration.

## Implemented

- Typed conversion requests and plans.
- MP3, M4A, Opus, FLAC and WAV audio profiles.
- MP4, WebM and MKV video profiles.
- Compatible video and audio stream copying.
- Selective transcoding of incompatible streams.
- Resolution reduction without intentional upscaling.
- Separate local audio and video input merging.
- Explicit video-only conversion.
- Restricted input protocols and demuxers.
- Source identity verification.
- Real FFmpeg progress, speed and ETA events.
- Cancellation before transactional publication.
- Full decoding and validation before commit.
- Non-overwriting destination publication.

## Processing states

resolving -> processing -> validating -> completed

Completed means that validated output was published.
Encoder progress alone never indicates completion.

## Codec policy

MP4 uses H.264 and AAC.
WebM uses compatible VP8, VP9, AV1, Opus or Vorbis
streams where possible.
MKV preserves compatible input streams by default.

Audio bitrate values are encoding targets, not a
guarantee of improved source quality.

FLAC conversion does not restore previously lost
information. Opus output uses 48000 Hz.

## Limitations

This engine accepts local media only.
Network transfer and provider authorization are separate.

Codec-name compatibility is not a complete container
compatibility proof. Unsupported combinations fail
without publishing output.

The engine selects the first ordinary video and first
audio stream. Multi-track selection is not implemented.

Separate input duration matching does not prove exact
timestamp alignment or audiovisual synchronization.

Metadata handling uses basic FFmpeg metadata mapping.
Cover art, lyrics and detailed tag policies are pending.

The timeout is enforced per processing stage and is
not yet a strict global wall-clock deadline.

Software encoding only. Hardware acceleration is pending.

File identity checks do not eliminate adversarial races.
Incomplete staging data is retained under the existing
storage recovery policy.

No UI changes or external downloads.
No new third-party dependencies.
Existing licensing obligations remain applicable.