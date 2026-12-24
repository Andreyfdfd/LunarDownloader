import time
import threading

from PyQt6.QtCore import (
    Qt, QTimer, QRectF,
    pyqtProperty, pyqtSignal, pyqtSlot
)

from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtQuick import QQuickPaintedItem
from PyQt6.QtQml import qmlRegisterType

from cat_core import CatCore


class LunarCatItem(QQuickPaintedItem):
    runningChanged = pyqtSignal()
    motionEnabledChanged = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.core = CatCore()
        self._lock = threading.Lock()
        self._frame = QImage()
        self._motion_enabled = False
        self._last_tick = time.monotonic()

        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setAcceptHoverEvents(False)
        self.setAntialiasing(True)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        self.visibleChanged.connect(self._sync)
        self.widthChanged.connect(self._resize)
        self.heightChanged.connect(self._resize)

        self._refresh()

    @pyqtProperty(bool, notify=runningChanged)
    def running(self):
        return self._timer.isActive()

    @pyqtProperty(bool, notify=motionEnabledChanged)
    def motionEnabled(self):
        return self._motion_enabled

    @motionEnabled.setter
    def motionEnabled(self, value):
        value = bool(value)

        if self._motion_enabled == value:
            return

        self._motion_enabled = value
        self.motionEnabledChanged.emit()
        self._sync()

    def _resize(self):
        self._sync()

    def _sync(self):
        active = (
            self._motion_enabled
            and self.isVisible()
            and self.width() >= 100
            and self.height() >= 100
        )

        previous = self._timer.isActive()

        self.core.set_motion(active)
        self._last_tick = time.monotonic()

        if active and not previous:
            self._timer.start()

        elif not active and previous:
            self._timer.stop()

        if previous != self._timer.isActive():
            self.runningChanged.emit()

        self._refresh()

    def _tick(self):
        now = time.monotonic()

        self.core.advance(now-self._last_tick)
        self._last_tick = now

        interval = 16 if self.core.game_phase >= 0 else 33

        if self._timer.interval() != interval:
            self._timer.setInterval(interval)

        self._refresh()

    def _refresh(self):
        # Render only the small mascot texture.
        width = max(1, min(720, round(self.width()*2)))
        height = max(1, min(500, round(self.height()*2)))

        frame = self.core.render(width, height)

        with self._lock:
            self._frame = frame

        self.update()

    @pyqtSlot(float, float)
    def reactAt(self, x, y):
        if not self.running:
            return

        scale = min(self.width()/360, self.height()/250)

        if scale <= 0:
            return

        px = (x-self.width()/2)/scale+180
        py = (y-self.height()/2)/scale+125

        if self.core.react(px, py):
            self._refresh()

    def paint(self, painter):
        # The render thread only reads an immutable frame.
        with self._lock:
            frame = QImage(self._frame)

        if frame.isNull():
            return

        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )

        painter.drawImage(
            QRectF(0, 0, self.width(), self.height()),
            frame
        )


def register_cat():
    qmlRegisterType(
        LunarCatItem,
        "Lunar.Mascot",
        1, 0,
        "LunarCatItem"
    )