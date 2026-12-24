import sys
import time
import traceback
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QObject, QUrl, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuickControls2 import QQuickStyle

from controller import OrbitController
from cat_quick import register_cat
from interactive_search import InteractiveSearch
from media_test_fixture import synthetic_probe
from youtube_provider import SearchResult, SearchCancelled


BASE = Path(__file__).resolve().parent

app = QGuiApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
QQuickStyle.setStyle("Basic")
register_cat()


class FakeProvider:
    def search(self, query, cancel=None):
        for _ in range(20):
            if cancel.is_set():
                raise SearchCancelled("Cancelled")

            time.sleep(0.01)

        if query == "empty":
            return []

        return [
            SearchResult(
                "dQw4w9WgXcQ",
                query,
                "Synthetic test",
                120,
                "",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            )
        ]


network = "--network" in sys.argv

search = InteractiveSearch(
    None if network else FakeProvider(),
    analysis_probe=None if network else synthetic_probe
)

controller = OrbitController()
engine = QQmlApplicationEngine()

warnings = []
state = {"finished": False}


def fail(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    app.exit(70)


sys.excepthook = fail


def capture(items):
    for item in items:
        warnings.append(item.toString())
        print(item.toString(), file=sys.stderr, flush=True)


engine.warnings.connect(capture)
engine.rootContext().setContextProperty("orbit", controller)
engine.rootContext().setContextProperty(
    "functionalSearch", search
)

engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))

roots = engine.rootObjects()
assert len(roots) == 1

window = roots[0]

workspace = window.findChild(
    QObject, "functionalSearchWorkspace"
)

field = window.findChild(
    QObject, "functionalSearchInput"
)

result_list = window.findChild(
    QObject, "youtubeResultList"
)

assert workspace is not None
assert field is not None
assert result_list is not None


def wait_state(expected, callback, timeout=45):
    deadline = time.monotonic() + timeout

    def poll():
        if search.state == expected:
            callback()
            return

        if search.state == "error" and expected != "error":
            raise AssertionError(search.error)

        assert time.monotonic() < deadline, (
            f"Expected {expected}; got {search.state}"
        )

        QTimer.singleShot(50, poll)

    poll()


def start():
    assert not search.active

    search.submit(
        "Бах токката и фуга ре минор"
        if network else "Synthetic result"
    )

    assert search.active
    assert workspace.property("visible")

    print("[PASS] Search workspace activation")

    wait_state("results", check_results)


def check_results():
    assert search.results
    assert result_list.property("count") == len(search.results)

    search.select(0)
    assert search.selected["id"] == search.results[0]["id"]

    print("[PASS] Result model and material selection")

    search.closeSelection()
    assert not search.selected

    if network:
        print(
            f"[PASS] Live QML result model: "
            f"{len(search.results)} items"
        )

        finish()
        return

    search.submit("obsolete")
    search.submit("latest")

    wait_state("results", check_latest)


def check_latest():
    assert search.results[0]["title"] == "latest"

    print("[PASS] Latest search result wins")

    search.submit("cancel")
    search.cancel()

    assert search.state == "cancelled"

    QTimer.singleShot(350, check_cancel)


def check_cancel():
    assert search.state == "cancelled"

    print("[PASS] Cancelled search cannot repopulate UI")

    search.submit("https://example.com/invalid")

    assert search.state == "error"
    assert search.error

    print("[PASS] Invalid URL error state")

    search.submit("empty")
    wait_state("empty", check_empty)


def check_empty():
    search.reset()

    assert not search.active
    assert not workspace.property("visible")
    assert not search.results

    print("[PASS] Empty results and home restoration")

    search.submit("shutdown")

    finish()


def finish():
    state["finished"] = True
    app.quit()


QTimer.singleShot(500, start)
QTimer.singleShot(60000, lambda: app.exit(124))

code = app.exec()

search.shutdown()

sip.delete(engine)
sip.delete(controller)

assert state["finished"]
assert not warnings

if code == 0:
    print("[PASS] INTERACTIVE SEARCH LIFECYCLE", flush=True)

sys.exit(code)