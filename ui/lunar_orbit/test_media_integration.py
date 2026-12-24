import time
import tempfile
from PyQt6.QtCore import QCoreApplication
from interactive_search import InteractiveSearch
from media_test_fixture import synthetic_probe

app = QCoreApplication([])

class Provider:
    def search(self, query, cancel=None):
        return []

search = InteractiveSearch(
    Provider(), analysis_probe=synthetic_probe
)

url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
selected = {"url": url, "title": "Test"}

def wait_ready():
    deadline = time.monotonic() + 5
    while not search.analysis.ready:
        app.processEvents()
        if time.monotonic() > deadline:
            raise AssertionError(search.analysis.state)
        time.sleep(0.01)

try:
    meta = search.metaObject()
    prop = meta.property(meta.indexOfProperty("analysis"))
    assert prop.typeName() == "QObject*"
    assert prop.read(search) is search.analysis

    config = search.media
    config.setMode("video")
    config.setQuality("До 2160p")

    assert config.availableQualities == []
    assert config.effectiveQuality == ""

    search._selected = selected
    search.selectionChanged.emit()

    wait_ready()

    assert config.videoAvailable
    assert config.audioAvailable
    assert config.quality == "До 2160p"
    assert config.effectiveQuality == "До 1080p"
    assert "До 2160p" not in config.availableQualities

    with tempfile.TemporaryDirectory() as destination:
        assert config.set_destination(destination)

        request = config.build_request(selected)
        assert request.quality == "До 1080p"

        try:
            config.build_request({
                "url": "https://www.youtube.com/watch?v=abcdefghijk"
            })
        except ValueError:
            pass
        else:
            raise AssertionError("Mismatched analysis accepted")

        config.setMode("audio")
        config.setQuality("320 kbps")
        assert config.effectiveQuality == "320 kbps"
        assert config.build_request(selected).quality == "320 kbps"

        config.setMode("video")
        assert config.quality == "До 2160p"

        search.closeSelection()
        assert search.analysis.state == "idle"
        assert config.availableQualities == []

        try:
            config.build_request(selected)
        except ValueError:
            pass
        else:
            raise AssertionError("Unanalysed request accepted")

    print("[PASS] Source identity and request restrictions")
    print("[PASS] Preferred and effective quality separation")
    print("[PASS] Selection lifecycle")

finally:
    search.shutdown()

print("[PASS] MEDIA INTEGRATION CONTRACT")