from PyQt6.QtCore import QObject
import os
from PyQt6.QtCore import pyqtProperty, pyqtSignal, pyqtSlot

from streaming_session import StreamingSession, SEARCH_LIMITS
from streaming_provider import StreamingYouTubeProvider
from search_preferences import SearchPreferences
from media_config import MediaConfiguration
from media_analysis import MediaAnalysis
from youtube_provider import classify, SearchError, SearchCancelled


class LegacyProviderAdapter:
    def __init__(self, provider):
        self.provider = provider

    def stream(self, query, on_batch, cancel=None, limit=20):
        results = self.provider.search(query, cancel=cancel)
        for offset in range(0, min(len(results), limit), 10):
            if cancel.is_set():
                raise SearchCancelled("Cancelled")
            on_batch(results[offset:offset + 10])


class InteractiveSearch(StreamingSession):
    selectionChanged = pyqtSignal()
    queryChanged = pyqtSignal()
    activeChanged = pyqtSignal()
    resultsChanged = pyqtSignal()
    settingsChanged = pyqtSignal()
    availabilityChanged = pyqtSignal()

    @pyqtProperty("QVariantList", notify=resultsChanged)
    def results(self):
        # Compatibility API. QML uses the incremental model.
        return self._model.snapshot()

    @pyqtProperty(int, notify=settingsChanged)
    def searchLimit(self):
        return self._search_limit

    @pyqtProperty(str, notify=settingsChanged)
    def settingsError(self):
        return self._settings_error

    @pyqtSlot(int)
    def setSearchLimit(self, value):
        if value not in SEARCH_LIMITS:
            return

        try:
            self._preferences.save(value)
        except (OSError, ValueError):
            self._settings_error = "Не удалось сохранить настройки."
            self.settingsChanged.emit()
            return

        self._search_limit = value
        self._settings_error = ""
        self.settingsChanged.emit()

    @pyqtProperty(bool, notify=availabilityChanged)
    def canShowMore(self):
        return (
            self._state == "results"
            and self._limit < SEARCH_LIMITS[-1]
            and self._model.count > 0
            and classify(self._submitted_query)[0] == "query"
        )

    @pyqtSlot()
    def showMore(self):
        if not self.canShowMore:
            return
        next_limit = next(
            value for value in SEARCH_LIMITS
            if value > self._limit
        )
        self._start(
            self._submitted_query,
            next_limit,
            preserve=True
        )

    def __init__(self, provider=None, analysis_probe=None):
        if provider is None:
            provider = StreamingYouTubeProvider(
                os.environ.get("LUNAR_YTDLP_PATH")
            )
        elif not hasattr(provider, "stream"):
            provider = LegacyProviderAdapter(provider)

        super().__init__(provider)
        self._preferences = SearchPreferences()
        self._search_limit = self._preferences.load()
        self._settings_error = ""
        self._submitted_query = ""
        self._model.countChanged.connect(self.resultsChanged.emit)
        self.changed.connect(self.availabilityChanged.emit)
        self._model.countChanged.connect(self.availabilityChanged.emit)

        self._query = ""
        self._selected = {}
        self._active = False
        self._media = MediaConfiguration(self)
        self._analysis = MediaAnalysis(
            probe=analysis_probe, parent=self
        )
        self.selectionChanged.connect(self._sync_analysis)
        self._media.attach_analysis(self._analysis)

    @pyqtProperty(QObject, constant=True)
    def analysis(self):
        return self._analysis

    def _sync_analysis(self):
        url = self._selected.get("url", "")
        if url:
            self._analysis.select(url)
        else:
            self._analysis.reset()

    def shutdown(self):
        self._analysis.shutdown()
        super().shutdown()


    @pyqtProperty(QObject, constant=True)
    def media(self):
        return self._media

    @pyqtProperty(str, notify=queryChanged)
    def query(self):
        return self._query

    @pyqtProperty(bool, notify=activeChanged)
    def active(self):
        return self._active

    @pyqtProperty("QVariantMap", notify=selectionChanged)
    def selected(self):
        return self._selected

    def _set_active(self, value):
        value = bool(value)
        if value != self._active:
            self._active = value
            self.activeChanged.emit()

    @pyqtSlot(str)
    def edit(self, value):
        value = str(value)[:2048]

        if value != self._query:
            self._query = value
            self.queryChanged.emit()

    @pyqtSlot(str)
    def submit(self, value):
        self.edit(value)
        self._selected = {}
        self.selectionChanged.emit()

        self._set_active(True)

        try:
            classify(self._query)
        except SearchError as exc:
            StreamingSession.reset(self)
            self._error = str(exc)
            self._state = "error"
            self.changed.emit()
            return

        self._submitted_query = self._query
        self.start(self._query, self._search_limit)

    @pyqtSlot(int)
    def select(self, index):
        result = self._model.get(index)
        if not result:
            return

        self._selected = result
        self.selectionChanged.emit()

    @pyqtSlot()
    def closeSelection(self):
        self._selected = {}
        self.selectionChanged.emit()

    @pyqtSlot()
    def reset(self):
        self._set_active(False)
        self._selected = {}
        self.selectionChanged.emit()
        StreamingSession.reset(self)
        self._submitted_query = ""
        self.edit("")