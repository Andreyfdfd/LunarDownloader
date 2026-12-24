import ast
import sys
import time
import threading
import traceback
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import (
    QCoreApplication,
    QTimer,
    QEventLoop,
)
from PyQt6.QtTest import QSignalSpy, QAbstractItemModelTester

from search_result_model import SearchResultModel
from streaming_session import StreamingSession
from youtube_provider import SearchResult, SearchCancelled


BASE = Path(__file__).resolve().parent

for path in BASE.glob("*.py"):
    ast.parse(path.read_text(encoding="utf-8-sig"))

print("[PASS] Python AST")

app = QCoreApplication(sys.argv)


def fail(kind, value, tb):
    traceback.print_exception(kind, value, tb)
    app.exit(70)
    raise SystemExit(70)


sys.excepthook = fail


def make_result(i, title="Synthetic"):
    identifier = f"{i:011d}"

    return SearchResult(
        identifier,
        f"{title} {i}",
        "Test provider",
        120,
        "",
        "https://www.youtube.com/watch?v=" + identifier
    )


def wait_until(predicate, timeout=5):
    started = time.monotonic()

    while not predicate():
        if time.monotonic() - started > timeout:
            raise TimeoutError("Condition not reached")

        app.processEvents(
            QEventLoop.ProcessEventsFlag.AllEvents
        )

        time.sleep(0.005)

    app.processEvents()


class FakeProvider:
    def stream(self, query, on_batch, cancel=None, limit=20):
        if query == "empty":
            return

        if query == "error":
            on_batch([make_result(0, query)])
            raise RuntimeError("Synthetic failure")

        for offset in range(0, limit, 10):
            if cancel.is_set():
                raise SearchCancelled("Cancelled")

            batch = [
                make_result(i, query)
                for i in range(
                    offset, min(offset + 10, limit)
                )
            ]

            on_batch(batch)

            if query.startswith("slow"):
                time.sleep(0.03)


model = SearchResultModel()

tester = QAbstractItemModelTester(
    model,
    QAbstractItemModelTester.FailureReportingMode.Warning
)

insertions = QSignalSpy(model.rowsInserted)
resets = QSignalSpy(model.modelReset)

assert model.append_batch(
    [make_result(0), make_result(1)]
) == 2

assert model.count == 2
assert len(insertions) == 1

assert model.append_batch(
    [make_result(1), make_result(2)]
) == 1

assert model.count == 3
assert len(insertions) == 2

assert len(resets) == 0

assert model.get(2)["id"] == "00000000002"
assert model.get(-1) == {}

copy = model.get(0)
copy["title"] = "Modified copy"

assert model.get(0)["title"] != "Modified copy"

model.clear()

assert model.count == 0
assert len(resets) == 1

print("[PASS] Incremental Qt model notifications")
print("[PASS] Duplicate filtering and snapshot isolation")


thread_errors = []


def illegal_mutation():
    try:
        model.append_batch([make_result(0)])
    except RuntimeError:
        thread_errors.append(True)


thread = threading.Thread(target=illegal_mutation)
thread.start()
thread.join()

assert thread_errors == [True]
assert model.count == 0

print("[PASS] Cross-thread mutation rejected")


session = StreamingSession(FakeProvider())

session_tester = QAbstractItemModelTester(
    session.model,
    QAbstractItemModelTester.FailureReportingMode.Warning
)

meta = session.metaObject()
prop = meta.property(meta.indexOfProperty("model"))

assert prop.typeName() == "QObject*"
assert prop.read(session) is session.model

for limit in (20, 50, 100, 500, 1000):
    session.start("normal", limit)

    wait_until(lambda: session.state != "searching")

    assert session.state == "results"
    assert session.model.count == limit
    assert session.model.get(limit - 1)["id"] == (
        f"{limit - 1:011d}"
    )

    print(f"[PASS] Streaming model: {limit} results")


session.start("slow progressive", 100)

wait_until(
    lambda: 0 < session.model.count < 100
)

assert session.state == "searching"

print("[PASS] Results visible before completion")

session.cancel()

preserved = session.model.count

assert session.state == "cancelled"
assert 0 < preserved < 100

wait_until(lambda: session._future is None)

assert session.model.count == preserved

print("[PASS] Cancellation preserves visible results")


session.start("slow obsolete", 1000)

wait_until(lambda: session.model.count > 0)

session.start("latest", 20)

wait_until(lambda: session.state != "searching")

assert session.state == "results"
assert session.model.count == 20

assert all(
    item["title"].startswith("latest")
    for item in session.model.snapshot()
)

print("[PASS] Obsolete generations rejected")


for i in range(100):
    session.start(f"rapid {i}", 20)

wait_until(lambda: session.state != "searching")

assert session.model.count == 20

assert all(
    item["title"].startswith("rapid 99")
    for item in session.model.snapshot()
)

print("[PASS] Rapid request replacement")


session.start("error", 20)

wait_until(lambda: session.state != "searching")

assert session.state == "error"
assert session.model.count == 1
assert session.error

print("[PASS] Partial results retained on failure")


session.start("empty", 20)

wait_until(lambda: session.state != "searching")

assert session.state == "empty"
assert session.model.count == 0

session.reset()

assert session.state == "idle"

print("[PASS] Empty and reset states")


session.start("slow shutdown", 1000)

wait_until(lambda: session.model.count > 0)

session.shutdown()

sip.delete(session_tester)
sip.delete(session)

print("[PASS] Active session shutdown")


for i in range(100):
    instance = StreamingSession(FakeProvider())
    child = instance.model

    assert child.parent() is instance

    instance.shutdown()
    sip.delete(instance)

    assert sip.isdeleted(child)

print("[PASS] 100 QObject lifecycle cycles")

sip.delete(tester)
sip.delete(model)

print("[PASS] STREAMING SESSION TESTS")