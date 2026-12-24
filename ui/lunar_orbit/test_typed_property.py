from PyQt6.QtCore import QObject
from PyQt6.QtGui import QGuiApplication
from PyQt6 import sip

from interactive_search import InteractiveSearch
from media_config import MediaConfiguration

app = QGuiApplication([])

class FakeProvider:
    def search(self, query, cancel=None):
        return []

for index in range(100):
    controller = InteractiveSearch(FakeProvider())

    meta = controller.metaObject()
    prop_index = meta.indexOfProperty("media")

    assert prop_index >= 0

    prop = meta.property(prop_index)

    assert prop.typeName() == "QObject*"
    assert prop.isConstant()

    media = prop.read(controller)

    assert isinstance(media, MediaConfiguration)
    assert media is controller.media
    assert media.parent() is controller

    media.setMode("video")
    assert media.mode == "video"

    media.setMode("audio")
    assert media.mode == "audio"

    controller.shutdown()
    sip.delete(controller)

    assert sip.isdeleted(media)

    if (index + 1) % 20 == 0:
        print(
            f"[PASS] QObject lifecycle: {index + 1}/100",
            flush=True
        )

print("[PASS] TYPED PROPERTY STRESS TEST", flush=True)