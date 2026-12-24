import math
import time
from collections import deque

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter

from cat_original_methods import OriginalCatMethods, smooth


class CatCore(OriginalCatMethods):
    WAIT_SECONDS = 60.0
    GAME_SECONDS = 6.0

    def __init__(self):
        self.variant = "home_live"
        self.motion = False
        self.animation_time = 0.0
        self.elapsed = 0.0
        self.game_phase = -1.0

        self.reaction_clicks = deque(maxlen=6)
        self.reaction_mood = "idle"
        self.reaction_until = 0.0
        self.reaction_started = 0.0
        self.reaction_gaze = 0.0

        self._width = 360
        self._height = 250

    def width(self):
        return self._width

    def height(self):
        return self._height

    def update(self):
        pass

    def set_motion(self, enabled):
        self.motion = bool(enabled)

        if not self.motion:
            self.game_phase = -1.0
            self.reaction_clicks.clear()
            self.reaction_mood = "idle"
            self.reaction_until = 0.0

    def advance(self, dt):
        if not self.motion:
            return

        dt = max(0.0, min(float(dt), 0.25))

        self.animation_time += dt

        cycle = self.WAIT_SECONDS + self.GAME_SECONDS
        self.elapsed = (self.elapsed + dt) % cycle

        self.game_phase = (
            self.elapsed - self.WAIT_SECONDS
            if self.elapsed >= self.WAIT_SECONDS
            else -1.0
        )

    def react(self, x, y):
        if not self.motion:
            return False

        if not (35 <= x <= 320 and 10 <= y <= 240):
            return False

        self.react_to_click(x)
        return True

    def draw_sun(self, painter):
        phase = self.game_phase

        if not 0 <= phase < 5.2:
            return

        scale = min(self.width()/360, self.height()/250)

        if scale <= 0:
            return

        radius = max(5.0, 15*scale)

        start_x = self.width()/2 + (42-180)*scale
        y = self.height()/2 + (204-125)*scale

        if phase < 0.8:
            alpha = smooth(phase/0.8)
            x = start_x + 12*scale*(1-alpha)

        elif phase < 2.0:
            alpha = 1.0
            x = start_x

        else:
            alpha = 1.0
            progress = min(1.0, (phase-2.0)/3.2)
            progress = 1.0-(1.0-progress)**2

            # Adapted boundary: the sun rolls out of the
            # mascot area instead of behind a QWidget panel.
            target_x = -radius-4

            x = start_x + (target_x-start_x)*progress

        self._sun_x = x
        self._sun_y = y
        self._sun_radius = radius
        self._sun_alpha = alpha

        self._sun_rotation = (
            (x-start_x)/max(radius, 1)
        )*180/math.pi

        painter.save()
        self.draw_sun_original(painter)
        painter.restore()

    def render(self, width=360, height=250):
        self._width = max(1, int(width))
        self._height = max(1, int(height))

        image = QImage(
            self._width,
            self._height,
            QImage.Format.Format_ARGB32_Premultiplied
        )

        image.fill(Qt.GlobalColor.transparent)

        painter = QPainter(image)

        try:
            painter.save()
            self.draw_original(painter)
            painter.restore()

            self.draw_sun(painter)
        finally:
            painter.end()

        return image