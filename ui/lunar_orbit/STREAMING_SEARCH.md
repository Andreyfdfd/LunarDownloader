# Streaming Search — R10.6.4.2b

## Scope

Independent streaming provider candidate.

- Requested limits: 1–1000 results.
- Incremental JSON parsing.
- Bounded producer queue and output.
- Batch callbacks and duplicate filtering.
- Idle and total timeouts.
- Cancellation and direct child-process cleanup.
- Compatibility search method returning a list.

## Validation

Synthetic subprocess tests cover 20, 50, 100, 500 and
1000 results, duplicate filtering, cancellation,
malformed responses, oversized lines, stderr pressure,
timeouts, nonzero exits and incremental delivery.

## Integration status

Not connected to the production search controller.
The existing QML model and provider remain unchanged.

Callbacks execute synchronously in the streaming caller.
The controller must transfer batches safely to the GUI
thread and reject obsolete request generations.

## Remaining limitations

Live provider capacity and latency are not established.
Descendant-process cleanup requires separate validation.
Actual GUI memory and frame-time performance are untested.
Delivered partial results must not be presented as a
successfully completed search after cancellation or failure.

No media downloads are performed.
Provider compliance and dependency licensing remain
mandatory before public distribution.
