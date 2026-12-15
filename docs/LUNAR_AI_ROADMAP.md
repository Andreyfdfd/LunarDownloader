# Lunar ecosystem — future AI integration

Owner-requested long-term roadmap; not current implementation scope.

All Lunar applications should expose a stable, documented CLI and a versioned local API over their shared application core. Prefer machine-readable JSON results, structured errors, job IDs, progress, cancellation and capability discovery. Design interfaces independently of GUI. Preserve existing offline operation.

Future optional Lunar MCP Gateway should expose approved capabilities to compatible AI clients, including local models. Local-only by default; no public network binding, arbitrary shell execution or unrestricted filesystem access. Require scoped permissions, explicit approval for destructive or sensitive operations, path validation, secret redaction, audit logs and resource limits. Never expose downloader credentials. Remote/cloud AI access requires a separately approved secure bridge and compatible client.

Suggested sequence: stable core -> CLI contract -> local API -> MCP adapters -> optional unified gateway. No mandatory paid hosting or external AI API. Actual implementation and release dates remain uncommitted. Existing document-first priorities remain unchanged.
