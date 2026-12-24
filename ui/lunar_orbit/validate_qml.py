import ast
import sys
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlEngine, QQmlComponent
from PyQt6.QtQuickControls2 import QQuickStyle
from PyQt6 import sip

BASE = Path(__file__).resolve().parent

for path in BASE.glob("*.py"):
    ast.parse(path.read_text(encoding="utf-8"))

print("[PASS] Python AST", flush=True)

app = QGuiApplication(sys.argv)
from cat_quick import register_cat
register_cat()
QQuickStyle.setStyle("Basic")
assert QQuickStyle.name() == "Basic"
engine = QQmlEngine()

from controller import OrbitController

controller = OrbitController()
engine.rootContext().setContextProperty("orbit", controller)
from interactive_search import InteractiveSearch
functional_search = InteractiveSearch()
engine.rootContext().setContextProperty("functionalSearch", functional_search)

names = [
    "OrbitButton.qml",
    "OrbitNav.qml",
    "OrbitAtmosphere.qml",
    "Main.qml"
]

failed = []

for name in names:
    component = QQmlComponent(
        engine,
        QUrl.fromLocalFile(str(BASE / name))
    )

    if component.isError():
        failed.append(name)

        for error in component.errors():
            print(
                error.toString(),
                file=sys.stderr,
                flush=True
            )

        continue

    if not component.isReady():
        failed.append(name)
        print("[FAIL] Component not ready:", name, flush=True)
        continue

    print("[PASS] QML compilation:", name, flush=True)

if failed:
    raise RuntimeError(
        "Invalid QML components: " + ", ".join(failed)
    )

if not sip.isdeleted(component):
    sip.delete(component)

if not sip.isdeleted(engine):
    functional_search.shutdown()
    sip.delete(engine)

if not sip.isdeleted(controller):
    sip.delete(controller)

print("[PASS] ALL QML COMPONENTS COMPILED", flush=True)