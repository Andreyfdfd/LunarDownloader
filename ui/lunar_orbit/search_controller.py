import threading
from concurrent.futures import ThreadPoolExecutor

from PyQt6.QtCore import (
    QObject, pyqtSignal, pyqtSlot, pyqtProperty
)

from youtube_provider import (
    YouTubeProvider,
    SearchCancelled,
    SearchError
)


class SearchController(QObject):
    changed = pyqtSignal()
    completed = pyqtSignal(int, object, str)

    def __init__(self, provider=None, parent=None):
        super().__init__(parent)

        self.provider = provider or YouTubeProvider()
        self.executor = ThreadPoolExecutor(max_workers=1)

        self._generation = 0
        self._cancel = None
        self._state = "idle"
        self._results = []
        self._error = ""
        self._closed = False

        self.completed.connect(self._receive)

    @pyqtProperty(str, notify=changed)
    def state(self):
        return self._state

    @pyqtProperty("QVariantList", notify=changed)
    def results(self):
        return self._results

    @pyqtProperty(str, notify=changed)
    def error(self):
        return self._error

    @pyqtSlot(str)
    def start(self, query):
        if self._closed:
            return

        self.cancel()

        generation = self._generation
        event = threading.Event()
        self._cancel = event

        self._state = "searching"
        self._results = []
        self._error = ""
        self.changed.emit()

        def worker():
            try:
                result = self.provider.search(query, cancel=event)

                if not event.is_set():
                    self.completed.emit(
                        generation,
                        [item.to_dict() for item in result],
                        ""
                    )

            except SearchCancelled:
                return

            except SearchError as exc:
                if not event.is_set():
                    self.completed.emit(generation, [], str(exc))

            except Exception:
                if not event.is_set():
                    self.completed.emit(
                        generation, [],
                        "Внутренняя ошибка поискового модуля."
                    )

        self.executor.submit(worker)

    @pyqtSlot()
    def cancel(self):
        self._generation += 1

        if self._cancel is not None:
            self._cancel.set()

        self._cancel = None

        if self._state == "searching":
            self._state = "idle"
            self.changed.emit()

    @pyqtSlot()
    def clear(self):
        self.cancel()
        self._state = "idle"
        self._results = []
        self._error = ""
        self.changed.emit()

    @pyqtSlot(int, object, str)
    def _receive(self, generation, results, error):
        if self._closed or generation != self._generation:
            return

        self._results = results
        self._error = error

        if error:
            self._state = "error"
        elif results:
            self._state = "results"
        else:
            self._state = "empty"

        self.changed.emit()

    def shutdown(self):
        self._closed = True
        self.cancel()
        self.executor.shutdown(
            wait=True,
            cancel_futures=True
        )