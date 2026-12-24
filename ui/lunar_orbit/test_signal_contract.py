import sys
from PyQt6.QtCore import QCoreApplication
from interactive_search import InteractiveSearch

app = QCoreApplication(sys.argv)


class FakeProvider:
    def search(self, query, cancel=None):
        return []


search = InteractiveSearch(FakeProvider())

events = []

search.activeChanged.connect(
    lambda: events.append(search.active)
)

try:
    meta = search.metaObject()
    index = meta.indexOfProperty("active")

    assert index >= 0

    prop = meta.property(index)

    assert prop.hasNotifySignal()
    assert bytes(prop.notifySignal().name()) == b"activeChanged"

    assert search.active is False

    search.submit("https://example.com/invalid")

    assert search.active is True
    assert search.state == "error"
    assert events == [True]

    search.submit("https://example.com/another")

    assert events == [True]

    search.reset()

    assert search.active is False
    assert events == [True, False]

    search.reset()

    assert events == [True, False]

    print("[PASS] Qt metaobject notification")
    print("[PASS] Activation and reset notifications")
    print("[PASS] Redundant notifications prevented")

finally:
    search.shutdown()

print("[PASS] SIGNAL CONTRACT TESTS")