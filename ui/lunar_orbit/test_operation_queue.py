"""Run with a synthetic local video path and a fresh output directory."""
import sys
import time
from pathlib import Path
from PyQt6.QtCore import QCoreApplication, QUrl
from media_config import MediaConfiguration
from operation_queue import OperationQueue

app = QCoreApplication([])
source = QUrl.fromLocalFile(str(Path(sys.argv[1]).resolve(strict=True)))
output = Path(sys.argv[2])
output.mkdir()
path = output / "queue.json"
config = MediaConfiguration()
config.set_destination(str(output))
queue = OperationQueue(path)
try:
    queue.toggle()
    queue.add(source, config)
    queue.add(source, config)
    assert len(queue.jobs) == 1
    config.setMode("video")
    queue.add(source, config)
    queue.tick()
    assert not queue.running
    queue.toggle()
    queue.tick()
    assert len(queue.running) == 2
    queue.cancel(1)
    deadline = time.monotonic() + 30
    while queue.running and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.02)
    assert [job["state"] for job in queue.jobs] == ["Completed", "Cancelled"], queue.rows
    queue.retry(1)
    queue.configure(1)
    queue.tick()
    assert len(queue.running) == 1
    config.setMode("audio")
    config.setFormat("WAV")
    queue.add(source, config)
finally:
    queue.shutdown()

restored = OperationQueue(path)
try:
    restored.tick()
    assert restored.parallel == 1 and not restored.running
    assert restored.jobs[-1]["state"] == "Interrupted"
    restored.retry(len(restored.jobs)-1)
    restored.cancel(-1)
    assert restored.jobs[-1]["state"] == "Cancelled"
    print("PASS parallel, duplicate, cancellation, retry, shutdown and recovery")
finally:
    restored.shutdown()
