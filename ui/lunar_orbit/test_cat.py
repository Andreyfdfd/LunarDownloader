import sys
import time
import traceback
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QObject, QUrl, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow
from PyQt6.QtQuickControls2 import QQuickStyle

from controller import OrbitController
from cat_core import CatCore
from cat_quick import LunarCatItem, register_cat

BASE = Path(__file__).resolve().parent

app = QGuiApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
QQuickStyle.setStyle("Basic")
register_cat()

def fail(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    app.exit(70)

sys.excepthook = fail

core = CatCore()

image = core.render()
assert not image.isNull()

opaque = sum(
    image.pixelColor(x, y).alpha() > 0
    for y in range(0, image.height(), 3)
    for x in range(0, image.width(), 3)
)

assert opaque > 100

print("[PASS] Original mascot produces visible pixels")

core.set_motion(True)

for i in range(6):
    assert core.react(183.5, 135)

    if i == 0:
        assert core.reaction_mood == "curious"

    if i == 2:
        assert core.reaction_mood == "surprised"

    if i == 5:
        assert core.reaction_mood == "annoyed"

    time.sleep(0.09)

print("[PASS] Original personality reactions")

until = core.reaction_until
core.react(183.5, 135)
assert core.reaction_until == until

print("[PASS] Annoyance duration cannot be extended")

core.elapsed = 59.9
core.advance(0.2)

assert core.game_phase >= 0

for phase in (0.1, 0.9, 1.9, 2.1, 3.0, 4.5, 5.1):
    core.game_phase = phase
    assert not core.render().isNull()

core.elapsed = 65.9
core.advance(0.2)

assert core.game_phase == -1

print("[PASS] Sun game phase and rendering smoke")

core.set_motion(False)

before = core.animation_time
core.advance(0.2)

assert core.animation_time == before
assert core.game_phase == -1

print("[PASS] Core reduced motion")

controller = OrbitController()
engine = QQmlApplicationEngine()
warnings = []

def capture(items):
    for item in items:
        warnings.append(item.toString())
        print(item.toString(), file=sys.stderr, flush=True)

engine.warnings.connect(capture)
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

mascot = window.findChild(QObject, "lunarMascot")
assert mascot is not None

if not isinstance(mascot, LunarCatItem):
    mascot = sip.cast(mascot, LunarCatItem)

def start():
    window.resize(1440, 900)
    controller.navigate(0)
    QTimer.singleShot(400, check_home)

def check_home():
    assert mascot.isVisible()
    assert mascot.running

    assert mascot.x() >= 0
    assert mascot.y() >= 0

    assert mascot.x()+mascot.width() <= window.width()+1
    assert mascot.y()+mascot.height() <= window.height()+1

    print("[PASS] Mascot visible inside home geometry")

    mascot.reactAt(
        mascot.width()/2,
        mascot.height()/2
    )

    assert mascot.core.reaction_mood == "curious"

    print("[PASS] Qt Quick reaction mapping")

    controller.navigate(1)

    QTimer.singleShot(250, check_navigation)

def check_navigation():
    assert not mascot.isVisible()
    assert not mascot.running

    print("[PASS] Navigation stops mascot")

    controller.navigate(0)
    controller.toggleMotion()

    QTimer.singleShot(250, check_reduced)

def check_reduced():
    assert not mascot.running

    controller.toggleMotion()

    QTimer.singleShot(250, check_restored)

def check_restored():
    assert mascot.running

    window.showMinimized()

    QTimer.singleShot(300, check_minimized)

def check_minimized():
    assert not mascot.running

    print("[PASS] Minimized mascot lifecycle")

    window.showNormal()
    window.resize(800, 600)

    QTimer.singleShot(300, check_compact)

def check_compact():
    assert not mascot.isVisible()
    assert not mascot.running

    print("[PASS] Compact layout yields mascot space")

    window.resize(1440, 900)

    QTimer.singleShot(300, check_final)

def check_final():
    assert mascot.running

    window.hide()

    QTimer.singleShot(200, finish)

def finish():
    assert not mascot.running
    assert not warnings

    print("[PASS] Hidden mascot lifecycle")

    app.quit()

QTimer.singleShot(700, start)
QTimer.singleShot(15000, lambda: app.exit(124))

code = app.exec()

functional_search.shutdown()
sip.delete(engine)
sip.delete(controller)

if warnings and code == 0:
    code = 71

if code == 0:
    print("[PASS] LUNAR CAT LIFECYCLE", flush=True)

sys.exit(code)