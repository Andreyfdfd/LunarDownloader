import sys
import traceback
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QObject, QUrl, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuickControls2 import QQuickStyle

from controller import OrbitController
from interactive_search import InteractiveSearch
from media_test_fixture import synthetic_probe
from youtube_provider import SearchResult
from cat_quick import register_cat

BASE = Path(__file__).resolve().parent

app = QGuiApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
QQuickStyle.setStyle("Basic")
register_cat()


class FakeProvider:
    def search(self, query, cancel=None):
        return [
            SearchResult(
                "dQw4w9WgXcQ",
                "Synthetic media",
                "Test",
                120,
                "",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            )
        ]


orbit = OrbitController()
search = InteractiveSearch(FakeProvider(), analysis_probe=synthetic_probe)

engine = QQmlApplicationEngine()
warnings = []
finished = False


def fail(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    app.exit(70)


sys.excepthook = fail


def capture(items):
    for item in items:
        warnings.append(item.toString())
        print(item.toString(), file=sys.stderr)


engine.warnings.connect(capture)

engine.rootContext().setContextProperty("orbit", orbit)
engine.rootContext().setContextProperty("functionalSearch", search)

engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))

assert len(engine.rootObjects()) == 1

window = engine.rootObjects()[0]

panel = window.findChild(QObject, "mediaOptions")
format_choice = window.findChild(QObject, "mediaFormatChoice")
quality_choice = window.findChild(QObject, "mediaQualityChoice")

assert panel is not None
assert format_choice is not None
assert quality_choice is not None


def start():
    search.submit("test")

    QTimer.singleShot(300, check_results)


def check_results():
    assert search.state == "results"

    search.select(0)

    QTimer.singleShot(150, check_audio)


def check_audio():
    assert search.analysis.ready
    assert search.media.audioAvailable
    assert search.media.videoAvailable
    assert panel.property("visible")
    assert format_choice.property("currentText") == "MP3"
    assert quality_choice.property("currentText") == "320 kbps"

    search.media.setMode("video")
    search.media.setFormat("MKV")
    search.media.setQuality("До 720p")

    QTimer.singleShot(150, check_video)


def check_video():
    assert format_choice.property("currentText") == "MKV"
    assert quality_choice.property("currentText") == "До 720p"

    print("[PASS] Media configuration QML bindings")

    search.media.setMode("audio")
    search.media.setFormat("FLAC")

    QTimer.singleShot(150, check_flac)


def check_flac():
    assert format_choice.property("currentText") == "FLAC"
    assert quality_choice.property("currentText") == (
        "Без потерь при преобразовании"
    )

    panel.setProperty("advanced", True)

    resize(0)


sizes = [
    (1920, 1080),
    (1440, 900),
    (1280, 720),
    (1024, 768),
    (800, 600),
]


def resize(index):
    if index == len(sizes):
        complete()
        return

    width, height = sizes[index]

    window.resize(width, height)

    def verify():
        assert panel.property("width") > 0
        assert panel.property("height") > 0
        assert format_choice.property("width") > 0
        assert quality_choice.property("width") > 0

        print(f"[PASS] Media context layout {width}x{height}")

        resize(index + 1)

    QTimer.singleShot(200, verify)


def complete():
    global finished

    search.closeSelection()
    search.reset()

    assert search.media.format == "FLAC"

    search.media.setMode("video")
    assert search.media.format == "MKV"
    assert search.media.quality == "До 720p"

    print("[PASS] Media preferences survive search reset")

    finished = True
    app.quit()


QTimer.singleShot(400, start)
QTimer.singleShot(20000, lambda: app.exit(124))

code = app.exec()

search.shutdown()

sip.delete(engine)
sip.delete(orbit)

assert finished
assert not warnings

if code == 0:
    print("[PASS] MEDIA QML LIFECYCLE")

sys.exit(code)