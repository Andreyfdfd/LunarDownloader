from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import queue
import threading

from PyQt6.QtCore import (
    QObject,
    QTimer,
    QThread,
    pyqtProperty,
    pyqtSignal,
    pyqtSlot,
)

from search_result_model import SearchResultModel
from streaming_provider import StreamingYouTubeProvider
from youtube_provider import SearchCancelled


SEARCH_LIMITS = (20, 50, 100, 500, 1000)
QUEUE_CAPACITY = 16
MAX_MESSAGES_PER_TICK = 8


@dataclass(frozen=True)
class SearchJob:
    generation: int
    query: str
    limit: int
    cancel: threading.Event


class StreamingSession(QObject):
    changed = pyqtSignal()

    def __init__(self, provider=None, parent=None):
        super().__init__(parent)

        self._provider = (
            provider if provider is not None
            else StreamingYouTubeProvider()
        )

        self._model = SearchResultModel(self)

        self._state = "idle"
        self._error = ""
        self._limit = 20

        self._generation = 0
        self._job = None
        self._pending = None
        self._future = None
        self._closed = False

        self._messages = queue.Queue(
            maxsize=QUEUE_CAPACITY
        )

        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="lunar-search"
        )

        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._drain)

    def _assert_thread(self):
        if QThread.currentThread() != self.thread():
            raise RuntimeError("Session called outside owner thread")

    @pyqtProperty(QObject, constant=True)
    def model(self):
        return self._model

    @pyqtProperty(str, notify=changed)
    def state(self):
        return self._state

    @pyqtProperty(str, notify=changed)
    def error(self):
        return self._error

    @pyqtProperty(int, notify=changed)
    def limit(self):
        return self._limit

    @pyqtProperty(bool, notify=changed)
    def busy(self):
        return self._state == "searching"

    def _publish(self, job, kind, value=None):
        while not job.cancel.is_set():
            try:
                self._messages.put(
                    (job.generation, kind, value),
                    timeout=0.05
                )

                return True

            except queue.Full:
                continue

        return False

    def _worker(self, job):
        def receive(batch):
            if not self._publish(job, "batch", batch):
                raise SearchCancelled("Search cancelled")

        try:
            self._provider.stream(
                job.query,
                receive,
                cancel=job.cancel,
                limit=job.limit
            )

        except SearchCancelled:
            self._publish(job, "cancelled")

        except Exception:
            self._publish(
                job,
                "error",
                "Не удалось завершить поиск."
            )

        else:
            self._publish(job, "complete")

    def _discard_messages(self):
        while True:
            try:
                self._messages.get_nowait()
            except queue.Empty:
                return

    def _launch_pending(self):
        if self._closed:
            return

        if self._future is not None:
            if not self._future.done():
                return

            self._future.result()
            self._future = None

        if self._pending is None:
            return

        job = self._pending
        self._pending = None
        self._job = job

        self._future = self._executor.submit(
            self._worker, job
        )

    @pyqtSlot(str, int)
    def start(self, query, limit):
        self._start(query, limit, preserve=False)

    def _start(self, query, limit, preserve=False):
        self._assert_thread()

        if self._closed:
            raise RuntimeError("Session is closed")

        if type(limit) is not int or limit not in SEARCH_LIMITS:
            raise ValueError("Unsupported search limit")

        query = query.strip()

        if not query or len(query) > 2048:
            raise ValueError("Invalid search query")

        if self._job is not None:
            self._job.cancel.set()

        if self._pending is not None:
            self._pending.cancel.set()

        self._generation += 1
        self._discard_messages()

        if not preserve:
            self._model.clear()

        self._limit = limit
        self._error = ""
        self._state = "searching"

        self._pending = SearchJob(
            self._generation,
            query,
            limit,
            threading.Event()
        )

        self.changed.emit()

        self._timer.start()
        self._launch_pending()

    def _drain(self):
        self._assert_thread()

        for _ in range(MAX_MESSAGES_PER_TICK):
            try:
                generation, kind, value = (
                    self._messages.get_nowait()
                )

            except queue.Empty:
                break

            if generation != self._generation:
                continue

            if self._state != "searching":
                continue

            if kind == "batch":
                self._model.append_batch(
                    value, self._limit
                )

            elif kind == "complete":
                self._state = (
                    "results" if self._model.count else "empty"
                )

                self.changed.emit()

            elif kind == "error":
                self._error = value
                self._state = "error"
                self.changed.emit()

            elif kind == "cancelled":
                self._state = "cancelled"
                self.changed.emit()

        self._launch_pending()

        if (
            self._future is None
            and self._pending is None
            and self._messages.empty()
        ):
            self._timer.stop()

    @pyqtSlot()
    def cancel(self):
        self._assert_thread()

        if self._state != "searching":
            return

        self._generation += 1

        if self._job is not None:
            self._job.cancel.set()

        if self._pending is not None:
            self._pending.cancel.set()
            self._pending = None

        self._discard_messages()

        self._state = "cancelled"
        self._error = ""

        self.changed.emit()

    @pyqtSlot()
    def reset(self):
        self._assert_thread()

        self.cancel()
        self._generation += 1

        self._discard_messages()
        self._model.clear()

        self._state = "idle"
        self._error = ""

        self.changed.emit()

    def shutdown(self):
        self._assert_thread()

        if self._closed:
            return

        self.cancel()
        self._closed = True

        self._timer.stop()

        if self._job is not None:
            self._job.cancel.set()

        if self._pending is not None:
            self._pending.cancel.set()
            self._pending = None

        self._executor.shutdown(
            wait=True,
            cancel_futures=True
        )

        self._discard_messages()