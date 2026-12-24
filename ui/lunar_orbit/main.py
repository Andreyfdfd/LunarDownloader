import sys
import os
import traceback
import faulthandler
from pathlib import Path

from PyQt6.QtCore import QUrl, QTimer, QObject
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtQuickControls2 import QQuickStyle
from PyQt6 import sip

from controller import OrbitController

BASE = Path(__file__).resolve().parent
faulthandler.enable()

app = QGuiApplication(sys.argv)
from cat_quick import register_cat
register_cat()
app.setApplicationName("Lunar Downloader")

def exception_hook(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    sys.stderr.flush()
    app.exit(70)

sys.excepthook = exception_hook

QQuickStyle.setStyle("Basic")
assert QQuickStyle.name() == "Basic"

print("[PASS] Qt Quick Controls style: Basic", flush=True)

controller = OrbitController()
engine = QQmlApplicationEngine()

warnings = []

def capture_warnings(items):
    for item in items:
        message = item.toString()
        warnings.append(message)
        print(message, file=sys.stderr, flush=True)

engine.warnings.connect(capture_warnings)
engine.rootContext().setContextProperty("orbit", controller)
from interactive_search import InteractiveSearch
functional_search = InteractiveSearch()
engine.rootContext().setContextProperty("functionalSearch", functional_search)
from operation_queue import OperationQueue
from media_config import MediaConfiguration
queue_dir = Path(os.environ["LOCALAPPDATA"]) / "LunarDownloader"
if "--self-test" in sys.argv:
    import tempfile
    (Path(os.environ["TEMP"]) / "LunarDownloader").mkdir(exist_ok=True)
    queue_test = tempfile.TemporaryDirectory(dir=Path(os.environ["TEMP"]) / "LunarDownloader")
    queue_dir = Path(queue_test.name)
from youtube_acquisition import YouTubePipeline
operations = OperationQueue(queue_dir / "operations.json", pipeline=YouTubePipeline())
local_config = MediaConfiguration()
engine.rootContext().setContextProperty("operations", operations)
engine.rootContext().setContextProperty("localConfig", local_config)
engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))

roots = engine.rootObjects()

if len(roots) != 1:
    raise RuntimeError("QML root creation failed")

window = roots[0]

(BASE / "process-id.txt").write_text(
    str(os.getpid()), encoding="ascii"
)

def test():
    assert controller.section == 0
    assert controller.query == ""

    controller.submit()
    assert not controller.submitted

    controller.editQuery("Toccata Re minor")
    controller.submit()
    assert controller.submitted

    controller.editQuery("Bach")
    assert not controller.submitted

    for i in range(60):
        controller.navigate(i % 6)
        assert controller.section == i % 6

    controller.navigate(3)
    local_config.set_destination(str(BASE))
    operations.toggle()
    operations.add(QUrl.fromLocalFile(str(BASE / "fixture.mkv")), local_config)
    assert operations.rows[-1]["state"] == "Queued"
    app.processEvents()
    operations.cancel(-1)
    controller.navigate(4)
    app.processEvents()
    assert operations.rows[-1]["state"] == "Cancelled"
    controller.navigate(5)
    controller.navigate(99)
    assert controller.section == 5

    for i in range(3):
        controller.selectSource(i)
        assert controller.source == i

    for i in range(20):
        controller.toggleMotion()

    assert not controller.reduced

    controller.navigate(0)

    search = window.findChild(QObject, "searchSurface")
    field = window.findChild(QObject, "queryField")

    assert search is not None
    assert field is not None

    for width, height in [
        (1920, 1080),
        (1440, 900),
        (1280, 720),
        (1024, 768),
        (800, 600)
    ]:
        window.setWidth(width)
        window.setHeight(height)
        app.processEvents()

        assert search.property("width") > 300
        assert field.property("width") > 100

        print(
            f"[PASS] Layout smoke {width}x{height}",
            flush=True
        )

    window.setWidth(1280)
    window.setHeight(800)

    controller.editQuery("")
    controller.selectSource(0)

    print(
        "Renderer:",
        QQuickWindow.graphicsApi().name,
        flush=True
    )

    if warnings:
        raise RuntimeError(
            f"QML warnings detected: {len(warnings)}"
        )

    print("[PASS] Controller state assertions", flush=True)
    print("[PASS] QML root and named controls", flush=True)
    print("[PASS] ORBIT FOUNDATION SMOKE", flush=True)

    app.quit()

if "--self-test" in sys.argv:
    QTimer.singleShot(1000, test)
    QTimer.singleShot(20000, lambda: app.exit(124))

exit_code = app.exec()
operations.shutdown()

# Destroy QML objects while the Python controller is still alive.
if not sip.isdeleted(engine):
    functional_search.shutdown()
    sip.delete(engine)

if not sip.isdeleted(controller):
    sip.delete(controller)

if warnings:
    print(
        f"QML lifecycle warnings: {len(warnings)}",
        file=sys.stderr,
        flush=True
    )
    if exit_code == 0:
        exit_code = 71

if exit_code == 0:
    print("[PASS] Clean QML lifecycle", flush=True)

sys.exit(exit_code)