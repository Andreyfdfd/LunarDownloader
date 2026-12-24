"""Supply a local synthetic video and a fresh temporary directory."""
import sys
import time
from pathlib import Path
from PyQt6.QtCore import QCoreApplication, QUrl, QObject, pyqtSignal
from media_config import MediaConfiguration
from operation_queue import OperationQueue
from media_probe import explain_refusal, SourceRefusal


class Analysis(QObject):
    changed = pyqtSignal()
    ready = True
    url = "https://www.youtube.com/watch?v=abcdefghijk"
    summary = {"audioAvailable": True, "videoAvailable": True}
    videoQualities = ["До 360p"]


for diagnostic in (b"Private video", b"Sign in", b"HTTP Error 403", b"DRM protected"):
    try:
        explain_refusal(diagnostic + b" private-test-value")
    except SourceRefusal as error:
        assert "private-test-value" not in str(error)
    else:
        raise AssertionError(diagnostic)

app = QCoreApplication([])
folder = Path(sys.argv[2])
folder.mkdir()
log = folder / "история [1].log"
log.write_text("[1/2] Трек Пример недоступен для скачивания\n" * 2 + "ERROR: private-test-value", encoding="utf8")
queue = OperationQueue(folder / "jobs.json")
analysis = Analysis()
config = MediaConfiguration()
config.attach_analysis(analysis)
config.set_destination(str(folder))
video = QUrl.fromLocalFile(str(Path(sys.argv[1]).resolve(strict=True)))
try:
    queue.importStudio(video, config, {"url": "https://example.org/"})
    assert not queue.jobs
    for mode in ("audio", "video"):
        config.setMode(mode)
        queue.importStudio(video, config, {"url": analysis.url, "title": "Fixture"})
    assert queue.jobs[0]["bitrate"] == 320 and queue.jobs[1]["height"] == 360
    queue.analyzeYandex(QUrl.fromLocalFile(str(log)))
    queue.analyzeYandex(QUrl.fromLocalFile(str(log)))
    assert len(queue.jobs) == 3
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        queue.tick()
        if not queue.running:
            break
        time.sleep(.05)
    assert all(j["state"] == "Completed" for j in queue.jobs), queue.rows
    assert queue.jobs[-1]["detail"] == "Недоступных треков: 1 · Отказов: 2 · Других ошибок: 1", queue.rows
    assert "private-test-value" not in queue.path.read_text()
    queue.analyzeYandex(QUrl.fromLocalFile(str(log)))
    queue.tick()
    queue.cancel(-1)
    while queue.running and time.monotonic() < deadline:
        queue.tick()
        time.sleep(.05)
    assert queue.jobs[-1]["state"] == "Cancelled"
    print("PASS Studio fixture, refusal messages, PowerShell summary and cancellation")
finally:
    queue.shutdown()
