# Streaming Model — R10.6.4.2c

## Architecture

StreamingYouTubeProvider
    -> worker thread
    -> bounded message queue
    -> GUI-thread timer
    -> SearchResultModel
    -> future QML ListView integration

## Contracts

SearchResultModel uses incremental row insertion.
The result role contains an independent result map.

Supported session limits:
20, 50, 100, 500 and 1000.

The default limit is 20.

Only the GUI thread may mutate the Qt model.

The session uses one worker and at most one pending
replacement request.

The inter-thread message queue is bounded.

Cancellation retains already displayed results.
Errors retain partial results with an explicit error state.
Obsolete request generations cannot populate the model.

## Validation

- Qt model notification tests.
- Cross-thread mutation rejection.
- Synthetic searches up to 1000 results.
- Incremental delivery.
- Cancellation and partial results.
- Rapid request replacement.
- Empty and error states.
- Active shutdown.
- 100 QObject lifecycle cycles.

## Remaining work

The production QML interface is not yet connected.
Persistent search settings are not implemented.
Actual thumbnail resource limits remain unverified.
Live YouTube scalability remains unverified.
Shutdown relies on cooperative provider cancellation.

No media downloading is performed.