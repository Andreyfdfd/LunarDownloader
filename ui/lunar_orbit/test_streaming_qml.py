import sys
import time
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QObject, QUrl
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuickControls2 import QQuickStyle

from controller import OrbitController
from cat_quick import register_cat
from interactive_search import InteractiveSearch
from media_test_fixture import synthetic_probe
from search_preferences import SearchPreferences
from youtube_provider import SearchResult, SearchCancelled

BASE = Path(__file__).resolve().parent
app = QGuiApplication(sys.argv)
QQuickStyle.setStyle("Basic")
register_cat()


class Provider:
    def stream(self, query, on_batch, cancel=None, limit=20):
        for offset in range(0, limit, 10):
            if cancel.is_set():
                raise SearchCancelled("Cancelled")
            on_batch([
                SearchResult(
                    f"{index:011d}",
                    f"Track {index}",
                    "Synthetic",
                    120,
                    "",
                    f"https://www.youtube.com/watch?v={index:011d}"
                )
                for index in range(offset, min(offset + 10, limit))
            ])
            time.sleep(0.012)


def wait(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while not predicate():
        app.processEvents()
        assert time.monotonic() < deadline, "Timeout"
        time.sleep(0.005)
    app.processEvents()


prefs = SearchPreferences()
assert prefs.load() == 20

search = InteractiveSearch(Provider(), analysis_probe=synthetic_probe)
orbit = OrbitController()
engine = QQmlApplicationEngine()
warnings = []
engine.warnings.connect(
    lambda items: warnings.extend(x.toString() for x in items)
)
engine.rootContext().setContextProperty("orbit", orbit)
engine.rootContext().setContextProperty("functionalSearch", search)
engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))

assert len(engine.rootObjects()) == 1
window = engine.rootObjects()[0]
result_list = window.findChild(QObject, "youtubeResultList")
choice = window.findChild(QObject, "searchLimitChoice")

assert result_list is not None
assert choice is not None

try:
    orbit.navigate(5)
    app.processEvents()
    assert choice.property("visible")

    for index, limit in enumerate((20, 50, 100, 500, 1000)):
        search.setSearchLimit(limit)
        app.processEvents()
        assert search.searchLimit == limit
        assert prefs.load() == limit
        assert choice.property("currentIndex") == index

        orbit.navigate(0)
        search.submit("Synthetic")
        wait(lambda: search.state == "results")
        assert search.model.count == limit
        assert result_list.property("count") == limit
        search.select(limit - 1)
        assert search.selected["id"] == f"{limit - 1:011d}"
        search.closeSelection()
        print(f"[PASS] QML model and persistent limit: {limit}")

    search.setSearchLimit(1000)
    search.submit("Progressive")
    wait(lambda: search.model.count > 0)
    assert search.busy
    search.select(0)
    assert search.selected
    search.cancel()
    count = search.model.count
    assert search.state == "cancelled"

    end = time.monotonic() + 0.3
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)

    assert search.model.count == count
    print("[PASS] Progressive selection and cancellation")

    search.setSearchLimit(20)
    search.submit("Extension")
    wait(lambda: search.state == "results")
    search.select(0)
    selected = search.selected
    assert search.canShowMore
    search.showMore()
    assert search.model.count >= 20
    wait(lambda: search.state == "results")
    assert search.model.count == 50
    assert search.searchLimit == 20
    assert search.selected == selected
    assert prefs.load() == 20
    print("[PASS] Expansion preserves selection and preference")

    search.setSearchLimit(100)
    restarted = InteractiveSearch(Provider(), analysis_probe=synthetic_probe)
    assert restarted.searchLimit == 100
    restarted.shutdown()
    sip.delete(restarted)
    search.setSearchLimit(20)

    for width, height in (
        (1920, 1080), (1440, 900), (1280, 720),
        (1024, 768), (800, 600)
    ):
        window.setWidth(width)
        window.setHeight(height)
        orbit.navigate(5)
        app.processEvents()
        assert choice.property("visible")
        assert choice.property("width") > 0
        orbit.navigate(0)
        app.processEvents()
        assert result_list.property("width") > 0

    print("[PASS] Five layout sizes")
finally:
    search.shutdown()
    sip.delete(engine)
    sip.delete(orbit)

assert not warnings, "\n".join(warnings)
print("[PASS] STREAMING QML INTEGRATION")