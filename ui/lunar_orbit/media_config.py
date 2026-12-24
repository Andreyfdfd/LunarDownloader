from dataclasses import dataclass, asdict
from pathlib import Path
from urllib.parse import urlsplit
import os

from PyQt6.QtCore import (
    QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
)


AUDIO_FORMATS = ("MP3", "FLAC", "M4A", "WAV", "Opus")
VIDEO_FORMATS = ("MP4", "WebM", "MKV")

AUDIO_QUALITIES = {
    "MP3": ("128 kbps", "192 kbps", "256 kbps", "320 kbps"),
    "M4A": ("128 kbps", "192 kbps", "256 kbps"),
    "Opus": ("96 kbps", "128 kbps", "160 kbps", "192 kbps"),
    "FLAC": ("Без потерь при преобразовании",),
    "WAV": ("PCM",),
}

VIDEO_QUALITIES = (
    "Лучшее доступное",
    "До 2160p",
    "До 1440p",
    "До 1080p",
    "До 720p",
    "До 480p",
    "До 360p",
)

SAMPLE_RATES = (
    "Исходная",
    "44100 Hz",
    "48000 Hz",
)


@dataclass(frozen=True)
class MediaRequest:
    schema_version: int
    source: str
    url: str
    title: str
    mode: str
    format: str
    quality: str
    destination: str
    sample_rate: str
    metadata: bool
    cover: bool

    def to_dict(self):
        return asdict(self)


class MediaConfiguration(QObject):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self._mode = "audio"

        self._preferences = {
            "audio": {"format": "MP3", "quality": "320 kbps"},
            "video": {"format": "MP4", "quality": "До 1080p"},
        }

        self._destination = ""
        self._sample_rate = "Исходная"
        self._metadata = True
        self._cover = True
        self._error = ""
        self._analysis = None

    def attach_analysis(self, analysis):
        if self._analysis is not None:
            raise RuntimeError("Analysis already attached")
        self._analysis = analysis
        analysis.changed.connect(self.changed.emit)
        self.changed.emit()

    @pyqtProperty(bool, notify=changed)
    def sourceReady(self):
        return self._analysis is not None and self._analysis.ready

    @pyqtProperty(bool, notify=changed)
    def audioAvailable(self):
        return self.sourceReady and bool(
            self._analysis.summary.get("audioAvailable")
        )

    @pyqtProperty(bool, notify=changed)
    def videoAvailable(self):
        return self.sourceReady and bool(
            self._analysis.summary.get("videoAvailable")
        )

    @pyqtProperty("QStringList", notify=changed)
    def availableQualities(self):
        if self._analysis is None:
            return self.qualities

        if not self.sourceReady:
            return []

        if self.mode == "audio":
            return self.qualities if self.audioAvailable else []

        return self._analysis.videoQualities

    @pyqtProperty(str, notify=changed)
    def effectiveQuality(self):
        options = self.availableQualities

        if not options:
            return ""

        if self.quality in options:
            return self.quality

        if self.mode == "video" and self.quality.startswith("До "):
            limit = int(self.quality.split()[-1][:-1])
            candidates = [value for value in options
                          if value in VIDEO_QUALITIES[1:]
                          and int(value.split()[-1][:-1]) <= limit]
            return max(candidates, key=lambda value: int(value.split()[-1][:-1]), default="")

        return ""

    def _current(self):
        return self._preferences[self._mode]

    @pyqtProperty(str, notify=changed)
    def mode(self):
        return self._mode

    @pyqtProperty(str, notify=changed)
    def format(self):
        return self._current()["format"]

    @pyqtProperty(str, notify=changed)
    def quality(self):
        return self._current()["quality"]

    @pyqtProperty("QStringList", notify=changed)
    def formats(self):
        return list(
            AUDIO_FORMATS
            if self._mode == "audio"
            else VIDEO_FORMATS
        )

    @pyqtProperty("QStringList", notify=changed)
    def qualities(self):
        if self._mode == "video":
            return list(VIDEO_QUALITIES)

        return list(AUDIO_QUALITIES[self.format])

    @pyqtProperty(str, notify=changed)
    def destination(self):
        return self._destination

    @pyqtProperty(str, notify=changed)
    def sampleRate(self):
        return self._sample_rate

    @pyqtProperty("QStringList", constant=True)
    def sampleRates(self):
        return list(SAMPLE_RATES)

    @pyqtProperty(bool, notify=changed)
    def metadata(self):
        return self._metadata

    @pyqtProperty(bool, notify=changed)
    def cover(self):
        return self._cover

    @pyqtProperty(str, notify=changed)
    def error(self):
        return self._error

    @pyqtProperty(str, notify=changed)
    def qualityHint(self):
        if self._mode == "video":
            return (
                "Разрешение ограничивается возможностями источника. "
                "Доступные потоки проверяются перед загрузкой."
            )

        if self.format in ("FLAC", "WAV"):
            return (
                "Преобразование не восстанавливает "
                "потерянное качество исходной записи."
            )

        return (
            "Указан целевой битрейт выходного файла, "
            "а не качество исходного потока."
        )

    @pyqtSlot(str)
    def setMode(self, value):
        if value in ("audio", "video") and value != self._mode:
            self._mode = value
            self.changed.emit()

    @pyqtSlot(str)
    def setFormat(self, value):
        if value not in self.formats or value == self.format:
            return

        self._current()["format"] = value

        if self.quality not in self.qualities:
            self._current()["quality"] = self.qualities[-1]

        self.changed.emit()

    @pyqtSlot(str)
    def setQuality(self, value):
        if value in self.qualities and value != self.quality:
            self._current()["quality"] = value
            self.changed.emit()

    @pyqtSlot(str)
    def setSampleRate(self, value):
        if value in SAMPLE_RATES and value != self._sample_rate:
            self._sample_rate = value
            self.changed.emit()

    @pyqtSlot(bool)
    def setMetadata(self, value):
        if value != self._metadata:
            self._metadata = value
            self.changed.emit()

    @pyqtSlot(bool)
    def setCover(self, value):
        if value != self._cover:
            self._cover = value
            self.changed.emit()

    @pyqtSlot(QUrl)
    def setDestinationUrl(self, url):
        if not url.isLocalFile():
            self._error = "Выберите локальную папку."
            self.changed.emit()
            return

        self.set_destination(url.toLocalFile())

    def set_destination(self, value):
        try:
            path = Path(value)

            if not path.is_absolute():
                raise ValueError("Required absolute path")

            path = path.resolve(strict=True)

            if not path.is_dir():
                raise ValueError("Required directory")

            if not os.access(path, os.W_OK):
                raise ValueError("Directory not writable")

        except (OSError, ValueError, RuntimeError):
            self._error = "Папка недоступна для сохранения."
            self.changed.emit()
            return False

        self._destination = str(path)
        self._error = ""
        self.changed.emit()
        return True

    def build_request(self, selected):
        from youtube_provider import classify

        if not isinstance(selected, dict):
            raise ValueError("No material selected")

        kind, url = classify(str(selected.get("url") or ""))

        if kind != "url":
            raise ValueError("Invalid media URL")

        if not self._destination:
            raise ValueError("Destination not selected")

        destination = Path(self._destination).resolve(strict=True)

        if not destination.is_dir():
            raise ValueError("Destination unavailable")

        if self.format not in self.formats:
            raise ValueError("Unsupported format")

        if self.quality not in self.qualities:
            raise ValueError("Unsupported quality")

        effective = self.effectiveQuality

        if self._analysis is not None:
            if not self.sourceReady or self._analysis.url != url:
                raise ValueError("Source analysis not ready")

            if not effective:
                raise ValueError("Source mode unavailable")

        if not effective:
            raise ValueError("Unsupported effective quality")

        return MediaRequest(
            schema_version=1,
            source="youtube",
            url=url,
            title=str(selected.get("title") or "")[:500],
            mode=self.mode,
            format=self.format,
            quality=effective,
            destination=str(destination),
            sample_rate=(
                self.sampleRate
                if self.mode == "audio"
                else "Исходная"
            ),
            metadata=self.metadata,
            cover=self.cover if self.mode == "audio" else False,
        )