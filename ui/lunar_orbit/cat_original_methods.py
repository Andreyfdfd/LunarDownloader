# Derived from original Music Local Lunar Cat.
# Original source and license preserved in this workspace.
import math
import time
from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen

def smooth(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)

class OriginalCatMethods:

    def draw_original(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self.animation_time if self.motion else 0
        scale = min(self.width() / 360, self.height() / 250)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(scale, scale)
        p.translate(-180, -125)
        gold = QColor('#d4b52c')
        bright = QColor('#ffdf00')
        dark = QColor('#0c0c0f')
        p.setBrush(Qt.BrushStyle.NoBrush)
        for radius, alpha in ((112, 22), (103, 42)):
            color = QColor(gold)
            color.setAlpha(alpha)
            p.setPen(QPen(color, 1))
            p.drawEllipse(QPointF(180, 119), radius, radius)
        p.save()
        p.translate(0, math.sin(t * 0.8) * 2)
        paw_hook = getattr(self, 'paint_live_paw', None)
        if callable(paw_hook):
            paw_hook(p, gold, dark)
        outer = QPainterPath()
        outer.addEllipse(QRectF(86, 23, 188, 188))
        inner = QPainterPath()
        inner.addEllipse(QRectF(137, 5, 169, 169))
        moon = outer.subtracted(inner)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(gold)
        p.drawPath(moon)
        body = QPainterPath()
        body.moveTo(143, 191)
        body.cubicTo(126, 166, 139, 137, 148, 127)
        body.lineTo(145, 96)
        body.lineTo(166, 111)
        body.quadTo(183, 104, 199, 112)
        body.lineTo(222, 95)
        body.lineTo(219, 128)
        body.cubicTo(235, 153, 222, 176, 205, 179)
        body.lineTo(210, 191)
        body.closeSubpath()
        p.setBrush(dark)
        p.setPen(QPen(gold, 1.6))
        p.drawPath(body)
        mood_reader = getattr(self, 'personality_state', None)
        mood, gaze = mood_reader() if callable(mood_reader) else ('idle', 0.0)
        sway = math.sin(t * 1.6) * 8
        if mood == 'annoyed':
            sway = math.sin(t * 8.0) * 12
        tail = QPainterPath(QPointF(205, 185))
        tail.cubicTo(248, 213, 276 + sway, 173, 252 + sway, 160)
        tail.quadTo(239 + sway, 154, 243 + sway, 169)
        pen = QPen(gold, 5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(tail)
        blinking = self.motion and t % 5.5 > 5.25
        p.setPen(QPen(bright, 1.8))
        for x in (165, 202):
            eye = QPainterPath(QPointF(x - 5, 137))
            if mood == 'annoyed':
                eye = QPainterPath(QPointF(x - 5, 131 if x < 180 else 137))
                eye.lineTo(x + 5, 137 if x < 180 else 131)
            elif mood in ('curious', 'surprised'):
                p.save()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(bright)
                p.drawEllipse(QPointF(x + gaze * 3, 135), 3.5, 6 if mood == 'surprised' else 4.5)
                p.restore()
                continue
            elif blinking:
                eye.lineTo(x + 5, 137)
            elif self.variant == 'search_welcome':
                p.save()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(bright)
                p.drawEllipse(QPointF(x, 135), 3.5, 5)
                p.restore()
                continue
            else:
                eye.quadTo(x, 130, x + 5, 137)
            p.drawPath(eye)
        nose = QPainterPath(QPointF(180, 146))
        nose.lineTo(187, 146)
        nose.lineTo(183.5, 150)
        nose.lineTo(180, 146)
        p.drawPath(nose)
        mouth = QPainterPath(QPointF(175, 153))
        mouth.quadTo(179, 158, 183.5, 150)
        mouth.quadTo(188, 158, 192, 153)
        p.drawPath(mouth)
        p.setPen(QPen(gold, 0.9))
        for y in (146, 153):
            p.drawLine(QPointF(151, y), QPointF(136, y - 3))
            p.drawLine(QPointF(216, y), QPointF(231, y - 3))
        p.restore()
        self.paint_accessory(p, gold, bright, dark)
        for x, y, radius in ((74, 47, 4), (287, 60, 5), (299, 112, 2), (65, 138, 2)):
            p.setPen(QPen(gold, 1.2))
            p.drawLine(QPointF(x - radius, y), QPointF(x + radius, y))
            p.drawLine(QPointF(x, y - radius), QPointF(x, y + radius))

    def paint_accessory(self, p, gold, bright, dark):
        p.save()
        p.setPen(QPen(gold, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.variant == 'update':
            p.setBrush(gold)
            p.drawRoundedRect(QRectF(155, 164, 58, 43), 4, 4)
            p.setBrush(bright)
            p.drawRoundedRect(QRectF(151, 158, 66, 12), 3, 3)
            p.drawRect(QRectF(181, 159, 7, 48))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(166, 144, 18, 14))
            p.drawEllipse(QRectF(184, 144, 18, 14))
        elif self.variant == 'favorites':
            heart = QPainterPath()
            heart.moveTo(184, 207)
            heart.cubicTo(143, 180, 145, 153, 165, 157)
            heart.quadTo(178, 157, 184, 170)
            heart.quadTo(190, 157, 203, 157)
            heart.cubicTo(223, 153, 225, 180, 184, 207)
            heart.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bright)
            p.drawPath(heart)
            p.setPen(QPen(gold, 1))
            p.setBrush(dark)
            p.drawEllipse(QPointF(154, 183), 8, 6)
            p.drawEllipse(QPointF(214, 183), 8, 6)
        elif self.variant == 'history':
            for i in range(5):
                x = 70 + i * 21
                y = 222 - i % 2 * 12
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(gold)
                p.drawEllipse(QPointF(x, y), 4, 3)
                for dx in (-4, 0, 4):
                    p.drawEllipse(QPointF(x + dx, y - 6), 1.7, 2)
        elif self.variant == 'search':
            p.save()
            p.translate(207, 142)
            p.rotate(-24)
            p.setPen(QPen(dark, 1.5))
            p.setBrush(gold)
            p.drawRoundedRect(QRectF(0, -8, 68, 16), 3, 3)
            p.setBrush(bright)
            p.drawRoundedRect(QRectF(54, -12, 16, 24), 3, 3)
            p.setBrush(dark)
            p.drawRoundedRect(QRectF(-4, -6, 9, 12), 2, 2)
            p.restore()
        elif self.variant == 'tracks':
            p.setPen(QPen(bright, 4))
            p.drawArc(QRectF(137, 101, 92, 86), 0, 180 * 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bright)
            for x in (132, 220):
                p.drawRoundedRect(QRectF(x, 133, 14, 30), 5, 5)
        elif self.variant == 'albums':
            p.setPen(QPen(gold, 1.5))
            p.setBrush(dark)
            p.drawEllipse(QPointF(184, 184), 33, 33)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for r in (26, 20, 14):
                p.setPen(QPen(QColor('#51472a'), 1))
                p.drawEllipse(QPointF(184, 184), r, r)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bright)
            p.drawEllipse(QPointF(184, 184), 9, 9)
            p.setBrush(dark)
            p.drawEllipse(QPointF(184, 184), 2, 2)
        elif self.variant == 'artists':
            p.setPen(QPen(gold, 2.5))
            p.drawLine(QPointF(265, 143), QPointF(265, 218))
            p.drawLine(QPointF(246, 218), QPointF(284, 218))
            p.setBrush(bright)
            p.drawRoundedRect(QRectF(254, 107, 22, 42), 10, 10)
            p.setPen(QPen(dark, 1))
            for y in range(113, 131, 5):
                p.drawLine(QPointF(258, y), QPointF(272, y))
        elif self.variant == 'genres':
            for strand in range(5):
                wave = QPainterPath()
                for x in range(25, 336, 3):
                    y = 205 + strand * 7 + math.sin(x * 0.045 + strand * 0.35) * 8
                    if x == 25:
                        wave.moveTo(x, y)
                    else:
                        wave.lineTo(x, y)
                color = QColor(gold)
                color.setAlpha(130 - strand * 17)
                p.setPen(QPen(color, 1.3))
                p.drawPath(wave)
        elif self.variant in ('playlist_detail', 'search_welcome'):
            p.setPen(QPen(bright, 3))
            p.drawLine(QPointF(260, 105), QPointF(260, 151))
            p.drawLine(QPointF(260, 105), QPointF(281, 113))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bright)
            p.drawEllipse(QPointF(252, 151), 9, 6)
        p.restore()

    def paint_live_paw(self, p, gold, dark):
        phase = self.game_phase
        if phase < 0.8 or phase >= 3.2:
            return
        if phase < 2.0:
            extension = smooth((phase - 0.8) / 1.2)
            push = 0.0
        elif phase < 2.25:
            extension = 1.0
            push = smooth((phase - 2.0) / 0.25)
        else:
            extension = 1.0 - smooth((phase - 2.25) / 0.95)
            push = extension
        if extension <= 0:
            return
        p.save()
        tip_x = 145 - 79 * extension - 13 * push
        tip_y = 184 + 20 * extension
        paw = QPainterPath(QPointF(153, 177))
        paw.cubicTo(133, 180, tip_x + 25, tip_y - 9, tip_x, tip_y)
        pen = QPen(dark, 17)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(paw)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dark)
        p.drawEllipse(QPointF(tip_x - 2, tip_y), 10, 9)
        p.restore()

    def react_to_click(self, x):
        now = time.monotonic()
        if self.game_phase >= 0:
            return
        if self.reaction_mood == 'annoyed' and now < self.reaction_until:
            return
        while self.reaction_clicks and now - self.reaction_clicks[0] > 3.0:
            self.reaction_clicks.popleft()
        if self.reaction_clicks and now - self.reaction_clicks[-1] < 0.08:
            return
        self.reaction_clicks.append(now)
        count = len(self.reaction_clicks)
        self.reaction_gaze = max(-1.0, min(1.0, (x - 183.5) / 70))
        if count >= 6:
            mood = 'annoyed'
            duration = 3.5
            self.reaction_clicks.clear()
        elif count >= 3:
            mood = 'surprised'
            duration = 1.6
        else:
            mood = 'curious'
            duration = 1.3
        if mood != self.reaction_mood:
            self.reaction_started = now
        self.reaction_mood = mood
        self.reaction_until = now + duration
        self.update()

    def personality_state(self):
        if not self.motion or self.game_phase >= 0 or time.monotonic() >= self.reaction_until:
            self.reaction_mood = 'idle'
            return ('idle', 0.0)
        elapsed = time.monotonic() - self.reaction_started
        gaze = self.reaction_gaze * smooth(elapsed / 0.15)
        return (self.reaction_mood, gaze)

    def draw_sun_original(self, p):
        if not hasattr(self, '_sun_radius'):
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._sun_alpha)
        p.translate(self._sun_x, self._sun_y)
        p.rotate(self._sun_rotation)
        r = self._sun_radius
        gold = QColor('#d4b52c')
        dark_gold = QColor('#b89b25')
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(gold)
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setBrush(dark_gold)
        p.drawEllipse(QPointF(-r * 0.31, -r * 0.28), r * 0.15, r * 0.12)
        p.drawEllipse(QPointF(r * 0.32, r * 0.21), r * 0.11, r * 0.09)
        p.drawEllipse(QPointF(-r * 0.08, r * 0.47), r * 0.07, r * 0.07)
