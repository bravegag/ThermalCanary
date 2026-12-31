import math
from functools import lru_cache
from PyQt6.QtWidgets import QWidget, QSizePolicy
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QPainterPath
from thermalcanary.config import Config

ANIM_FPS = 60

# Thermal alert thresholds, Spec: docs/specs/core-monitoring.md#thermal-alerts
TEMP_WARM = 60   # °C, orange
TEMP_HOT  = 80   # °C, red
TEMP_CRIT = 90   # °C, bright red + blink



# Display accents only, in the gauge's native units. Keep high utilization
# distinct from high temperature. Alert and blink thresholds are independent.
CPU_TEMP_COLORS = ((30, '#43d8ff'), (50, '#53ef9e'), (70, '#ffdc59'),
                   (82, '#ff9a43'), (95, '#ff5168'))
COOLANT_COLORS = ((30, '#43d8ff'), (38, '#53ef9e'), (42, '#ffdc59'),
                  (45, '#ff9a43'), (50, '#ff5168'))
CPU_LOAD_COLORS = ((0, '#4fe9d6'), (40, '#49c7ff'), (75, '#a59aff'),
                   (100, '#ea88ff'))


_DEFAULT_GRADIENT = [
    (0.00, QColor('#00aaff')),
    (0.25, QColor('#39ff14')),
    (0.65, QColor('#ffd000')),
    (0.85, QColor('#ff8800')),
    (1.00, QColor('#ff2020')),
]


def _lerp_hsv(c1: QColor, c2: QColor, t: float) -> QColor:
    h1, s1, v1, a1 = c1.hsvHueF(), c1.hsvSaturationF(), c1.valueF(), c1.alphaF()
    h2, s2, v2, a2 = c2.hsvHueF(), c2.hsvSaturationF(), c2.valueF(), c2.alphaF()
    if h1 < 0: h1 = h2
    if h2 < 0: h2 = h1
    if h1 < 0: h1 = h2 = 0.0
    dh = h2 - h1
    if dh > 0.5:  dh -= 1.0
    if dh < -0.5: dh += 1.0
    h = (h1 + dh * t) % 1.0
    result = QColor()
    result.setHsvF(h, s1 + (s2 - s1) * t, v1 + (v2 - v1) * t, a1 + (a2 - a1) * t)
    return result


class Gauge(QWidget):
    _START  = 225
    _SPAN   = 270
    _TRACK  = 13
    _ARC    = 13
    _GLOW   = 28
    _NTICKS = 8

    def __init__(self, title: str, unit: str, lo: float, hi: float,
                 color: str, config: Config, warn: float | None = None,
                 crit: float | None = None, decimals: int = 0,
                 blink_above: float | None = None,
                 large_colors: tuple[tuple[float, str], ...] = ()):
        super().__init__()
        self.title       = title
        self.unit        = unit
        self.lo          = lo
        self.hi          = hi
        self._base       = QColor(color)  # kept for API compat; dynamic color overrides
        self._config     = config
        self.warn        = warn
        self.crit        = crit
        self.decimals    = decimals
        self.blink_above = blink_above
        self._target      = float(lo)
        self._cur         = float(lo)
        self._blink_on    = True
        self._blink_frame = 0
        self._unavailable = False
        self._gradient_stops = self._build_stops()
        span = (hi - lo) or 1.0
        self._large_stops = [((v - lo) / span, QColor(color)) for v, color in large_colors]

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(140, 140)

        anim = QTimer(self)
        anim.timeout.connect(self._step)
        anim.start(1000 // ANIM_FPS)

    def _build_stops(self) -> list[tuple[float, QColor]]:
        span = (self.hi - self.lo) or 1.0
        if self.warn is not None and self.crit is not None:
            warn_r = max(0.0, min(1.0, (self.warn - self.lo) / span))
            crit_r = max(0.0, min(1.0, (self.crit - self.lo) / span))
            mid_r  = (warn_r + crit_r) / 2
            return [
                (0.00,   QColor('#00aaff')),
                (0.25,   QColor('#39ff14')),
                (warn_r, QColor('#ffd000')),
                (mid_r,  QColor('#ff8800')),
                (crit_r, QColor('#ff2020')),
            ]
        return list(_DEFAULT_GRADIENT)

    def _color_for(self, ratio: float) -> QColor:
        ratio = max(0.0, min(1.0, ratio))
        stops = self._gradient_stops
        if self._large_stops:
            stops = self._large_stops
        if ratio <= stops[0][0]:
            return stops[0][1]
        if ratio >= stops[-1][0]:
            return stops[-1][1]
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= ratio <= p1:
                t = (ratio - p0) / (p1 - p0) if p1 > p0 else 0.0
                return _lerp_hsv(c0, c1, t)
        return stops[-1][1]

    def set_value(self, v: float):
        if self._unavailable:
            return
        self._target = max(self.lo, min(self.hi, float(v)))

    def set_sample(self, value: float):
        # Preserve the measured value even above the arc maximum. A recovered
        # coolant reading must never animate up from a stale value or zero.
        self._cur = self._target = float(value)
        self.update()

    def set_unavailable(self, flag: bool):
        self._unavailable = flag
        self.update()

    def set_label(self, text: str):
        self.title = text
        self.update()

    def _step(self):
        if self._unavailable:
            return
        d = self._target - self._cur
        if abs(d) > 0.02:
            self._cur += d * 0.14
            self.update()
        if self.blink_above is not None and self._cur >= self.blink_above:
            self._blink_frame = (self._blink_frame + 1) % 40
            new_on = self._blink_frame < 26
            if new_on != self._blink_on:
                self._blink_on = new_on
                self.update()
        elif not self._blink_on:
            self._blink_on = True
            self._blink_frame = 0
            self.update()

    @staticmethod
    @lru_cache(maxsize=128)
    def _outline(text):
        # Reuse glyphs during arc animations, independently of color and size.
        font = QFont('DejaVu Sans', -1, QFont.Weight.Black)
        font.setPixelSize(160)
        path = QPainterPath()
        path.addText(0, 0, font, text)
        return path, path.boundingRect()

    @staticmethod
    def _text(p, text, box, color, max_stretch=1.0):
        # Fit the actual ink, independent of font bearings and desktop DPI.
        path, bounds = Gauge._outline(text)
        if bounds.isEmpty():
            return
        sy = box.height() / bounds.height()
        sx = min(max_stretch * sy, box.width() / bounds.width())
        sy = min(sy, sx * 1.25)
        p.save()
        p.translate(box.center())
        p.scale(sx, sy)
        p.translate(-bounds.center())
        p.fillPath(path, color)
        p.restore()

    def paintEvent(self, _event):
        cfg = self._config
        w, h = self.width(), self.height()
        # Expand into the unused sides of portrait rows. Cap the aspect
        # ratio so a very wide desktop still has recognisable gauges.
        pad = self._ARC / 2 + 2
        height = min(w, h) - 2 * pad
        width = min(w - 2 * pad, height * 1.72)
        if height <= 0:
            return
        cx, cy = w / 2, h / 2
        rect = QRectF(cx - width/2, cy - height/2, width, height)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(cfg.get('track_color')), self._TRACK,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, int(self._START * 16), int(-self._SPAN * 16))
        self._draw_ticks(p, cx, cy, width/2, height/2)

        ratio = max(0.0, min(1.0, (self._cur - self.lo) / ((self.hi - self.lo) or 1.0)))
        col = self._color_for(ratio)
        if not self._unavailable and ratio > 0.01 and self._blink_on:
            glow = QColor(col)
            glow.setAlpha(40)
            for color, size in ((glow, self._GLOW), (col, self._ARC)):
                p.setPen(QPen(color, size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(rect, int(self._START * 16), int(-ratio * self._SPAN * 16))

        inset = min(self._ARC + 3, height * .09)
        inner = rect.adjusted(inset, inset, -inset, -inset)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(cfg.get('inner_color')))
        p.drawEllipse(inner)
        iw, ih = inner.width(), inner.height()
        self._text(p, self.title.upper(),
                   QRectF(cx-iw*.30, cy-ih*.397, iw*.60, ih*.102), QColor('#ffffff'))
        if self._unavailable:
            self._text(p, '—', QRectF(cx-iw*.19, cy-ih*.05, iw*.38, ih*.10),
                       QColor('#b3b1ce'))
        else:
            self._text(p, f'{self._cur:.{self.decimals}f}',
                       QRectF(cx-iw*.429, cy-ih*.232, iw*.858, ih*.464), col, 1.24)
            self._text(p, self.unit,
                       QRectF(cx-iw*.21, cy+ih*.309, iw*.42, ih*.152), col, 1.06)
        p.end()

    def _draw_ticks(self, p: QPainter, cx: float, cy: float, rx: float, ry: float):
        p.setPen(QPen(QColor(self._config.get('tick_color')), 1.5))
        for i in range(self._NTICKS + 1):
            rad = math.radians(self._START - i * self._SPAN / self._NTICKS)
            ca, sa = math.cos(rad), math.sin(rad)
            p.drawLine(QPointF(cx + (rx - 2) * ca, cy - (ry - 2) * sa),
                       QPointF(cx + (rx - 12) * ca, cy - (ry - 12) * sa))
