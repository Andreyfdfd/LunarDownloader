# Media Acquisition — R10.6.5f.1

## Implemented

- Provider-independent direct media transfer.
- Explicit source authorization gate.
- Exact hostname allowlist.
- HTTPS-only production transport.
- Loopback-only HTTP test mode.
- Redirect rejection.
- No inherited proxy configuration.
- Response content-type and encoding checks.
- Declared and actual transfer size limits.
- Optional expected size and SHA256 verification.
- Incremental SHA256 calculation.
- Actual transfer throughput and estimated remaining time.
- Unknown-length progress handling.
- Cooperative cancellation.
- Bounded transient retries.
- Isolated acquisition directories.
- Integration with the existing conversion engine.

## Completion semantics

Acquisition completion means that bytes were received.
It does not establish media validity.

Final publication requires the existing conversion,
validation and transactional storage layers.

## Validation

Controlled local HTTP server using synthetic media.
End-to-end acquisition, conversion and publication.
Negative cases include unauthorized requests, redirects,
HTML responses, truncation, size limits, checksum mismatch,
access denial, cancellation and timeout.

## Limitations

Authorization is an application policy input, not proof
of legal permission.

Production HTTPS and certificate handling have not been
independently exercised by the loopback tests.

Hostname allowlisting is not comprehensive SSRF protection.
Provider-controlled trusted endpoints are required.

Socket operations may delay cancellation until timeout.
DNS resolution and blocking reads do not guarantee a strict
global wall-clock deadline.

MIME type and SHA256 without a trusted expected digest do
not establish source authenticity.

No resumable transfers, segmented streaming, adaptive
manifest handling, provider authentication or automatic
redirect following.

Failed and completed acquisition staging data are retained
pending an explicit cleanup and recovery policy.

No YouTube download adapter is enabled by this step.
Provider-specific access and authorization require a
separate integration decision.

No new third-party dependencies.
No UI integration.