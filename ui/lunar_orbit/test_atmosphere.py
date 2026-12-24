import sys
import traceback
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QUrl, QObject, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtQuickControls2 import QQuickStyle

from controller import OrbitController

BASE = Path(__file__).resolve().parent

app = QGuiApplication(sys.argv)
from cat_quick import register_cat
register_cat()
app.setQuitOnLastWindowClosed(False)
QQuickStyle.setStyle("Basic")

controller = OrbitController()
engine = QQmlApplicationEngine()

warnings = []
state = {}

def exception_hook(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    app.exit(70)

sys.excepthook = exception_hook

def capture_warnings(items):
    for item in items:
        warnings.append(item.toString())
        print(item.toString(), file=sys.stderr, flush=True)

engine.warnings.connect(capture_warnings)
engine.rootContext().setContextProperty("orbit", controller)
from interactive_search import InteractiveSearch
functional_search = InteractiveSearch()
engine.rootContext().setContextProperty("functionalSearch", functional_search)
engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))

roots = engine.rootObjects()
assert len(roots) == 1

window = roots[0]

if not isinstance(window, QQuickWindow):
    window = sip.cast(window, QQuickWindow)

atmosphere = window.findChild(QObject, "orbitAtmosphere")
clock = window.findChild(QObject, "ambientClock")

assert atmosphere is not None
assert clock is not None

def phase():
    return float(atmosphere.property("ambientPhase"))

def running():
    return bool(clock.property("running"))

def start():
    assert running()
    state["initial"] = phase()
    QTimer.singleShot(400, check_motion)

def check_motion():
    assert phase() != state["initial"]
    print("[PASS] Ambient animation advances", flush=True)

    controller.navigate(1)
    assert running()

    controller.navigate(0)
    assert running()

    print("[PASS] Navigation preserves atmosphere", flush=True)

    controller.toggleMotion()
    assert not running()

    state["reduced"] = phase()
    QTimer.singleShot(350, check_reduced)

def check_reduced():
    assert phase() == state["reduced"]
    print("[PASS] Reduced motion stops ambient clock", flush=True)

    controller.toggleMotion()
    assert running()

    window.showMinimized()
    QTimer.singleShot(300, check_minimized)

def check_minimized():
    assert not running()
    state["minimized"] = phase()
    QTimer.singleShot(350, check_frozen)

def check_frozen():
    assert phase() == state["minimized"]
    print("[PASS] Minimized window stops ambient clock", flush=True)

    window.showNormal()
    QTimer.singleShot(350, check_restored)

def check_restored():
    assert running()
    assert phase() != state["minimized"]

    print("[PASS] Ambient animation resumes", flush=True)

    for _ in range(40):
        controller.toggleMotion()
        assert running() == (not controller.reduced)

    print("[PASS] Rapid motion-mode switching", flush=True)

    window.hide()
    QTimer.singleShot(300, check_hidden)

def check_hidden():
    assert not running()
    print("[PASS] Hidden window stops ambient clock", flush=True)

    assert not warnings
    app.quit()

QTimer.singleShot(800, start)
QTimer.singleShot(15000, lambda: app.exit(124))

exit_code = app.exec()

functional_search.shutdown()
sip.delete(engine)
sip.delete(controller)

if warnings and exit_code == 0:
    exit_code = 71

if exit_code == 0:
    print("[PASS] ATMOSPHERE LIFECYCLE", flush=True)

sys.exit(exit_code)