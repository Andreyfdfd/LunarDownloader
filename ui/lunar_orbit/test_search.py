import sys
import threading
import time

from PyQt6.QtCore import QCoreApplication

from youtube_provider import (
    classify,
    parse_result,
    YouTubeProvider,
    SearchResult,
    SearchError,
    SearchCancelled
)

from search_controller import SearchController


def reject(value):
    try:
        classify(value)
    except SearchError:
        return

    raise AssertionError("Invalid input accepted: " + value)


assert classify("Токката ре минор")[0] == "query"

assert classify(
    "https://youtu.be/dQw4w9WgXcQ"
)[1].endswith("v=dQw4w9WgXcQ")

assert classify(
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=test"
)[0] == "url"

for value in (
    "",
    "file:///C:/test",
    "https://example.com/video",
    "https://youtube.com.evil.example/watch?v=dQw4w9WgXcQ",
    "https://user@youtube.com/watch?v=dQw4w9WgXcQ",
    "https://youtube.com:8080/watch?v=dQw4w9WgXcQ",
    "https://youtu.be/invalid",
    "https://youtube.com/playlist?list=test",
    "test\nargument"
):
    reject(value)

print("[PASS] Input classification and URL validation")

item = parse_result({
    "id": "dQw4w9WgXcQ",
    "title": "Synthetic test",
    "duration": 120,
    "thumbnail": "https://evil.example/image.jpg"
})

assert item is not None
assert item.thumbnail == ""
assert item.duration == 120

assert parse_result({"id": "invalid"}) is None

print("[PASS] Result parsing and thumbnail validation")

provider = YouTubeProvider()

cancel = threading.Event()
cancel.set()

try:
    provider.search("test", cancel=cancel)
    raise AssertionError("Cancellation ignored")
except SearchCancelled:
    pass

print("[PASS] Provider pre-cancellation")

app = QCoreApplication(sys.argv)


class FakeProvider:
    def search(self, query, cancel=None):
        for _ in range(10):
            if cancel.is_set():
                raise SearchCancelled("Cancelled")

            time.sleep(0.01)

        if query == "error":
            raise SearchError("Synthetic error")

        if query == "empty":
            return []

        return [
            SearchResult(
                "dQw4w9WgXcQ", query, "Test",
                120, "", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
            )
        ]


controller = SearchController(FakeProvider())


def wait_for(state, timeout=3):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        app.processEvents()

        if controller.state == state:
            return

        time.sleep(0.01)

    raise AssertionError(
        f"Expected {state}, got {controller.state}"
    )


try:
    controller.start("old")
    controller.start("new")

    wait_for("results")
    assert controller.results[0]["title"] == "new"

    print("[PASS] Latest request wins")

    controller.start("cancel")
    controller.cancel()
    wait_for("idle")

    time.sleep(0.2)
    app.processEvents()
    assert controller.state == "idle"

    print("[PASS] Cancelled results ignored")

    controller.start("error")
    wait_for("error")
    assert controller.error

    controller.start("empty")
    wait_for("empty")

    controller.clear()
    assert controller.state == "idle"
    assert not controller.results

    print("[PASS] Error, empty and reset states")

finally:
    controller.shutdown()

print("[PASS] SEARCH UNIT TESTS")

if "--network" in sys.argv:
    results = provider.search(
        "Бах токката и фуга ре минор",
        limit=5
    )

    assert 1 <= len(results) <= 5
    assert len({item.id for item in results}) == len(results)

    for item in results:
        assert item.title
        assert item.url.startswith(
            "https://www.youtube.com/watch?v="
        )

        print(
            f"[RESULT] {item.title} | "
            f"{item.author} | {item.duration}"
        )

    print(f"[PASS] Live YouTube search: {len(results)} results")