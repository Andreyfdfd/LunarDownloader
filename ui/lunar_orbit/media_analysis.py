from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import threading
import time

from PyQt6.QtCore import (
    QObject,
    QTimer,
    pyqtProperty,
    pyqtSignal,
    pyqtSlot
)

from media_probe import MediaProbe, ProbeCancelled, SourceRefusal
from media_capabilities import MediaCapabilities
from youtube_provider import classify


@dataclass
class AnalysisJob:
    generation: int
    url: str
    cancel: threading.Event


class CapabilityCache:
    def __init__(
        self,
        capacity=64,
        ttl=600,
        clock=time.monotonic
    ):
        if not 1 <= capacity <= 64:
            raise ValueError("Invalid cache capacity")

        if not 0 < ttl <= 600:
            raise ValueError("Invalid cache lifetime")

        self.capacity = capacity
        self.ttl = ttl
        self.clock = clock
        self.entries = OrderedDict()

    def get(self, key):
        entry = self.entries.get(key)

        if entry is None:
            return None

        expires, value = entry

        if self.clock() >= expires:
            self.entries.pop(key, None)
            return None

        self.entries.move_to_end(key)
        return value

    def put(self, key, value):
        now = self.clock()

        for expired in [
            k for k, (deadline, _) in self.entries.items()
            if deadline <= now
        ]:
            self.entries.pop(expired, None)

        self.entries[key] = (now + self.ttl, value)
        self.entries.move_to_end(key)

        while len(self.entries) > self.capacity:
            self.entries.popitem(last=False)

    def clear(self):
        self.entries.clear()


class MediaAnalysis(QObject):
    changed = pyqtSignal()

    def __init__(self, probe=None, parent=None, cache=None):
        super().__init__(parent)

        self._probe = probe
        self._cache = (
            cache if cache is not None else CapabilityCache()
        )

        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="LunarMediaProbe"
        )

        self._generation = 0
        self._future = None
        self._job = None
        self._pending = None
        self._closed = False

        self._state = "idle"
        self._error = ""
        self._url = ""
        self._capabilities = None

        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._poll)

    @pyqtProperty(str, notify=changed)
    def state(self):
        return self._state

    @pyqtProperty(str, notify=changed)
    def error(self):
        return self._error

    @pyqtProperty(bool, notify=changed)
    def busy(self):
        return self._state == "loading"

    @pyqtProperty(bool, notify=changed)
    def ready(self):
        return self._state == "ready"

    @pyqtProperty(str, notify=changed)
    def url(self):
        return self._url

    @pyqtProperty("QVariantMap", notify=changed)
    def summary(self):
        value = self._capabilities

        if value is None:
            return {}

        return {
            "mediaId": value.media_id,
            "duration": value.duration or 0,
            "streamCount": len(value.streams),
            "audioAvailable": value.audio_available,
            "videoAvailable": value.video_available,
            "maximumHeight": value.maximum_height or 0,
            "maximumAudioBitrate":
                value.maximum_audio_bitrate or 0,
            "maximumFps": max((
                stream.fps or 0
                for stream in value.streams
                if stream.has_video
            ), default=0),
            "separateStreams":
                value.separate_streams_available,
            "audioCodecs": sorted({
                stream.audio_codec
                for stream in value.streams
                if stream.has_audio
            }),
            "videoCodecs": sorted({
                stream.video_codec
                for stream in value.streams
                if stream.has_video
            })
        }

    @pyqtProperty("QStringList", notify=changed)
    def videoQualities(self):
        if self._capabilities is None:
            return []

        return list(
            self._capabilities.video_quality_options()
        )

    def _invalidate(self):
        self._generation += 1

        if self._job is not None:
            self._job.cancel.set()

        if self._pending is not None:
            self._pending.cancel.set()

        self._pending = None

    @pyqtSlot(str)
    def select(self, url):
        self._select(url, force=False)

    def _select(self, url, force=False):
        if self._closed:
            return

        try:
            kind, canonical = classify(url)

            if kind != "url":
                raise ValueError("Media URL required")
        except Exception:
            self._invalidate()
            self._url = ""
            self._capabilities = None
            self._state = "error"
            self._error = "Некорректная ссылка на материал."
            self.changed.emit()
            return

        if (
            not force
            and canonical == self._url
            and self._state in ("loading", "ready")
        ):
            return

        self._invalidate()
        self._url = canonical
        self._error = ""
        self._capabilities = None

        cached = (
            None if force else self._cache.get(canonical)
        )

        if cached is not None:
            self._capabilities = cached
            self._state = "ready"
            self.changed.emit()
            return

        self._state = "loading"

        self._pending = AnalysisJob(
            self._generation,
            canonical,
            threading.Event()
        )

        self.changed.emit()
        self._launch_pending()

        if not self._timer.isActive():
            self._timer.start()

    def _execute(self, job):
        if job.cancel.is_set():
            raise ProbeCancelled("Cancelled")

        probe = (
            self._probe
            if self._probe is not None
            else MediaProbe()
        )

        result = probe.probe(
            job.url,
            cancel=job.cancel,
            timeout=60
        )

        if not isinstance(result, MediaCapabilities):
            raise TypeError("Unexpected capability result")

        if job.cancel.is_set():
            raise ProbeCancelled("Cancelled")

        return result

    def _launch_pending(self):
        if (
            self._closed
            or self._future is not None
            or self._pending is None
        ):
            return

        self._job = self._pending
        self._pending = None

        self._future = self._executor.submit(
            self._execute, self._job
        )

    def _poll(self):
        if self._closed:
            return

        if self._future is not None and self._future.done():
            future = self._future
            job = self._job

            self._future = None
            self._job = None

            current = (
                job.generation == self._generation
                and not job.cancel.is_set()
            )

            try:
                result = future.result()
            except ProbeCancelled:
                if current:
                    self._state = "cancelled"
                    self.changed.emit()
            except SourceRefusal as refusal:
                if current:
                    self._state = "error"
                    self._error = str(refusal)
                    self.changed.emit()
            except Exception:
                if current:
                    self._state = "error"
                    self._error = (
                        "Не удалось получить характеристики "
                        "материала. Повторите попытку."
                    )
                    self.changed.emit()
            else:
                if current:
                    self._cache.put(job.url, result)
                    self._capabilities = result
                    self._state = "ready"
                    self._error = ""
                    self.changed.emit()

        self._launch_pending()

        if self._future is None and self._pending is None:
            self._timer.stop()

    @pyqtSlot()
    def retry(self):
        if self._url and not self._closed:
            self._select(self._url, force=True)

    @pyqtSlot()
    def cancel(self):
        if self._closed or self._state != "loading":
            return

        self._invalidate()
        self._state = "cancelled"
        self._error = ""
        self._capabilities = None
        self.changed.emit()

    @pyqtSlot()
    def reset(self):
        if self._closed:
            return

        self._invalidate()
        self._url = ""
        self._state = "idle"
        self._error = ""
        self._capabilities = None
        self.changed.emit()

    def shutdown(self):
        if self._closed:
            return

        self._closed = True
        self._invalidate()
        self._timer.stop()

        self._executor.shutdown(
            wait=True,
            cancel_futures=True
        )

        self._future = None
        self._job = None
        self._cache.clear()
        self._capabilities = None