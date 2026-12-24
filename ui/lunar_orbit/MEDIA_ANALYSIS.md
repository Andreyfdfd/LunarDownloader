# Async Media Analysis — R10.6.4.3b

## Architecture

MediaAnalysis is an independent QObject controller.
MediaProbe executes metadata discovery in one worker.
The GUI thread polls completed work using a QTimer.

## Public interface

Properties:
- state
- error
- busy
- ready
- url
- summary
- videoQualities

Operations:
- select(url)
- retry()
- cancel()
- reset()
- shutdown()

States:
idle, loading, ready, error, cancelled.

## Resource limits

One active worker and at most one pending request.
Pending requests are replaced by the latest selection.
Obsolete generations cannot update the visible result.
In-memory LRU cache: 64 entries, TTL 600 seconds.
No persistent raw metadata or stream URL storage.

## Lifecycle

The owner must call shutdown before destroying the controller.
Cancellation is cooperative and depends on the probe implementation.

## Validation scope

Synthetic Qt event-loop, cache, cancellation,
rapid selection, retry, reset and lifecycle tests.

## Remaining integration

Connect the controller to InteractiveSearch selection.
Expose the controller through a typed QObject property.
Display analysis state in OrbitMediaOptions.qml.
Apply source-dependent quality options.
Verify actual QML bindings and live selection.

The accepted QML interface is unchanged in this step.
No media downloading or conversion is performed.