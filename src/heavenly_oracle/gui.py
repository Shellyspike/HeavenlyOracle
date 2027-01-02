"""Optional Qt Widgets interface for three-coin divination."""

import json
import math
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QUrl,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QTextLayout,
    QTextOption,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import divination

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets" / "gui"
INDEX = ROOT / "knowledge" / "index.json"

PAPER = "#F2F1E9"
LIGHT_JADE = "#D8DFD4"
INK = "#263C35"
JADE = "#53786A"
BRONZE = "#806231"

THROW_TEXT = "Бросить монеты"
CONFIRM_TEXT = "Истолковать результат"

ACTION_KEYS = (
    Qt.Key.Key_Return,
    Qt.Key.Key_Enter,
    Qt.Key.Key_Space,
)

LANDINGS = (520, 560, 600)
FLIGHT = 520
LINE_END = 750
FINAL_END = LINE_END + 500

EASE = QEasingCurve(QEasingCurve.Type.InOutCubic)


STYLE = f"""
QDialog#oracle {{
    background-color: {PAPER};
}}
QLabel#counter {{
    color: #38564C;
}}
QLabel {{
    background-color: transparent;
    color: {INK};
}}
QWidget#separator {{
    background-color: {LIGHT_JADE};
}}
QPushButton {{
    border: 2px solid transparent;
    border-radius: 8px;
    padding: 0;
}}
QPushButton#action {{
    background-color: {JADE};
    color: #ffffff;
}}
QPushButton#action:hover {{
    background-color: #476B5E;
}}
QPushButton#action:pressed {{
    background-color: {INK};
}}
QPushButton#cancel {{
    background-color: transparent;
    color: {INK};
}}
QPushButton#cancel:hover,
QPushButton#cancel:pressed {{
    background-color: {LIGHT_JADE};
}}
QPushButton:focus {{
    border: 2px solid {BRONZE};
}}
"""


@lru_cache(maxsize=1)
def load_fonts() -> tuple[str, str]:
    """Register the bundled fonts once per application."""
    families = []
    for filename in ("Inter.ttf", "NotoSansSC.ttf"):
        path = ASSETS / filename
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            raise RuntimeError(f"Cannot load font: {path}")
        names = QFontDatabase.applicationFontFamilies(font_id)
        if not names:
            raise RuntimeError(f"Missing font family: {path}")
        families.append(names[0])
    return families[0], families[1]


def make_font(size: int, weight=QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(list(load_fonts()))
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def load_names(path: Path = INDEX) -> dict[int, tuple[str, str]]:
    """Read complete Chinese and Russian names from the knowledge index."""
    records = json.loads(path.read_text(encoding="utf-8"))["hexagrams"]
    names = {}
    for record in records:
        number = record["number"]
        zh = record["name_zh"]
        ru = record["name_ru"]
        if type(number) is not int or number in names:
            raise ValueError(f"Invalid hexagram number: {number}")
        if not all(isinstance(s, str) and s.strip() for s in (zh, ru)):
            raise ValueError(f"Missing name for hexagram {number}")
        names[number] = (zh, ru)
    if set(names) != set(range(1, 65)):
        raise ValueError("Expected hexagrams 1 through 64")
    return names


def progress(t, start, end):
    return min(1.0, max(0.0, (t - start) / (end - start)))


def coin_frame(t, i, initial, target):
    u = progress(t, LANDINGS[i] - FLIGHT, LANDINGS[i])
    turns = 4 if initial == target else 5
    cosine = math.cos(math.pi * turns * (1 - (1 - u) ** 1.35))
    side = initial if cosine >= 0 else 5 - initial
    return u, max(0.055, abs(cosine)), target if u >= 1 else side


class Coin(QWidget):
    """One ordered coin, rendered from the supplied SVG resources."""

    def __init__(self, renderers, parent=None):
        super().__init__(parent)
        self.setFixedSize(80, 80)
        self.renderers = renderers
        self.set_side(3)

    def set_side(self, value: int):
        if value not in self.renderers:
            raise ValueError(f"Invalid coin side: {value}")
        self.side = value
        self.setAccessibleName(
            "Надпись, 3" if value == 3 else "Оборотная сторона, 2"
        )
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        self.renderers[self.side].render(painter, QRectF(self.rect()))
        painter.end()


class ActionButton(QPushButton):
    """Activate once on key release and suppress accidental confirmation."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setAutoDefault(False)
        self.setDefault(False)
        self.setAutoRepeat(False)
        self.setFixedSize(480, 60)
        self._held_key = None
        self._guard = QElapsedTimer()
        self._blocked_mouse = False

    def guard_confirmation(self):
        self._guard.start()

    def _guard_active(self):
        return (
            self._guard.isValid()
            and self._guard.elapsed() < QApplication.doubleClickInterval()
        )

    def keyPressEvent(self, event):
        if event.key() in ACTION_KEYS:
            event.accept()
            if not event.isAutoRepeat() and self._held_key is None:
                self._held_key = event.key()
                self.setDown(True)
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() in ACTION_KEYS:
            event.accept()
            if not event.isAutoRepeat() and self._held_key == event.key():
                self._held_key = None
                self.setDown(False)
                self.click()
            return
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        self._held_key = None
        self.setDown(False)
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._blocked_mouse = self._guard_active()
            if self._blocked_mouse:
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._guard_active():
            self._blocked_mouse = True
            self.setDown(False)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._blocked_mouse:
            self._blocked_mouse = False
            self.setDown(False)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class HexagramView(QWidget):
    """Draw six bottom-up lines and a complete bilingual caption."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(224, 232)
        self.setFont(make_font(15))
        self.lines = []
        self.changing = set()
        self.caption = ""

    def display(self, lines, changing=(), caption=""):
        self.lines = list(lines)
        self.changing = set(changing)
        self.caption = caption
        description = [
            f"{i}: {'ян' if line == 'yang' else 'инь'}"
            + (", меняется" if i in self.changing else "")
            for i, line in enumerate(self.lines, 1)
        ]
        self.setAccessibleName(caption or "Гексаграмма")
        self.setAccessibleDescription(". ".join(description))
        self.update()

    @staticmethod
    def row_y(position: int) -> int:
        return (6 - position) * 34

    def caption_layout(self):
        layout = QTextLayout(self.caption, self.font())
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WordWrap)
        option.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.setTextOption(option)

        layout.beginLayout()
        count = 0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(224)
            line.setPosition(QPointF(0, count * 19))
            count += 1
        layout.endLayout()
        return layout

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor(INK)
        waiting = QPen(QColor("#78877D"), 1)
        waiting.setDashPattern([6.0, 5.0])
        marker = QPen(QColor(BRONZE), 2.5)
        marker.setCapStyle(Qt.PenCapStyle.RoundCap)

        for position in range(1, 7):
            y = self.row_y(position)
            if position > len(self.lines):
                painter.setPen(waiting)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(24.5, y + 2.5, 175, 13))
                continue

            polarity = self.lines[position - 1]
            if polarity == "yang":
                painter.fillRect(24, y + 2, 176, 14, ink)
            else:
                painter.fillRect(24, y + 2, 76, 14, ink)
                painter.fillRect(124, y + 2, 76, 14, ink)

            if position in self.changing:
                painter.setPen(marker)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                if polarity == "yang":
                    painter.drawEllipse(QRectF(207.25, y + 2.25, 13.5, 13.5))
                else:
                    painter.drawLine(209, y + 4, 219, y + 14)
                    painter.drawLine(209, y + 14, 219, y + 4)

        if self.caption:
            painter.setPen(ink)
            layout = self.caption_layout()
            top = 188 + (44 - layout.lineCount() * 19) / 2
            layout.draw(painter, QPointF(0, top))

        painter.end()


class Arrow(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(32, 232)
        self.setAccessibleName("Переходит в")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(BRONZE), 2.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(4, 94, 27, 94)
        painter.drawLine(19, 86, 27, 94)
        painter.drawLine(19, 102, 27, 94)
        painter.end()


def snapshot(widget):
    """Render a widget onto a transparent, DPI-aware pixmap."""
    ratio = widget.devicePixelRatioF()
    image = QPixmap(widget.size() * ratio)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.GlobalColor.transparent)
    widget.render(
        image,
        QPoint(),
        renderFlags=QWidget.RenderFlag.DrawChildren,
    )
    return image


class Overlay(QWidget):
    """Paint the moving parts of the oracle dialog."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event):
        d = self.parentWidget()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        for i, coin in enumerate(d.coins):
            u = d.flight[i]
            lift = 4 * u * (1 - u)
            center = coin.mapTo(d, QPoint(40, 40))
            p.save()
            p.translate(center.x(), center.y() - 13 * lift)
            p.scale(1.0, d.scale[i])
            coin.renderers[coin.side].render(
                p, QRectF(-40, -40, 80, 80)
            )
            p.restore()

        origin = d.primary.parentWidget().mapTo(d, QPoint())
        p.translate(origin)

        def draw(image, x, opacity=1.0):
            if opacity > 0:
                p.setOpacity(opacity)
                p.drawPixmap(x, 0, image)

        x = d.primary_x
        if d.line_alpha < 1:
            # Keep all other rows fully opaque.
            y = d.primary.row_y(d.position)
            p.save()
            p.setClipRect(0, y, 480, 20)
            draw(d.before, x, 1 - d.line_alpha)
            draw(d.after, x, d.line_alpha)
            p.restore()

            p.save()
            p.setClipRect(0, y + 20, 480, 232 - y - 20)
            draw(d.after, x)
            p.restore()

            if y:
                p.save()
                p.setClipRect(0, 0, 480, y)
                draw(d.after, x)
                p.restore()
        else:
            draw(d.after, x)

        if d.pending is not None:
            p.save()
            p.setClipRect(0, 188, 480, 44)
            draw(d.caption_image, x, d.final_alpha)
            p.restore()

            if d.has_related:
                draw(d.related_image, 256, d.related_alpha)
                draw(d.arrow_image, 224, d.arrow_alpha)

        p.end()


def load_coin_sound(parent):
    """Preload one throw. Multimedia is optional even in the GUI."""
    path = ASSETS / "coin-drop.wav"
    if not path.is_file():
        return None
    try:
        from PySide6.QtMultimedia import QMediaDevices, QSoundEffect

        if QMediaDevices.defaultAudioOutput().isNull():
            return None
        effect = QSoundEffect(parent)
        effect.setSource(QUrl.fromLocalFile(str(path)))
        return effect
    except (ImportError, OSError, RuntimeError):
        return None


class OracleDialog(QDialog):
    """A single divination session with an explicit confirmation step."""

    # Zero-based coin index and its final side.
    landed = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("oracle")
        self.setWindowTitle("HeavenlyOracle 天機")
        self.setWindowIcon(QIcon(str(ASSETS / "heavenly-oracle.ico")))
        self.setFixedSize(528, 584)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setStyleSheet(STYLE)

        self.names = load_names()
        self.values: list[int] = []
        self.calculated: divination.DivinationResult | None = None

        renderers = {}
        for value, filename in ((3, "heads.svg"), (2, "tails.svg")):
            path = ASSETS / filename
            renderer = QSvgRenderer(str(path), self)
            if not renderer.isValid():
                raise RuntimeError(f"Cannot load SVG: {path}")
            renderers[value] = renderer

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 0, 24, 2)
        layout.setSpacing(0)

        header = QWidget()
        header.setFixedSize(480, 79)
        self.ducks = QLabel(header)
        self.ducks.setGeometry(336, 2, 144, 72)
        path = ASSETS / "ducks.png"
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            raise RuntimeError(f"Cannot load PNG: {path}")
        self.ducks.setPixmap(pixmap)
        self.ducks.setScaledContents(True)
        layout.addWidget(header)

        separator = QWidget()
        separator.setObjectName("separator")
        separator.setFixedSize(480, 1)
        layout.addWidget(separator)
        layout.addSpacing(16)

        coin_row = QHBoxLayout()
        coin_row.setSpacing(26)
        coin_row.setContentsMargins(0, 0, 0, 0)
        coin_row.addStretch()
        self.coins = [Coin(renderers) for _ in range(3)]
        for coin in self.coins:
            coin_row.addWidget(coin)
        coin_row.addStretch()
        layout.addLayout(coin_row)
        layout.addSpacing(14)

        self.counter = QLabel("0 из 6 бросков")
        self.counter.setObjectName("counter")
        self.counter.setFixedSize(480, 24)
        self.counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.counter.setFont(make_font(17, QFont.Weight.Medium))
        layout.addWidget(self.counter)
        layout.addSpacing(16)

        figures = QWidget()
        figures.setFixedSize(480, 232)
        self.primary = HexagramView(figures)
        self.primary.move(128, 0)
        self.arrow = Arrow(figures)
        self.arrow.move(224, 0)
        self.related = HexagramView(figures)
        self.related.move(256, 0)
        self.arrow.hide()
        self.related.hide()
        layout.addWidget(figures)

        self.action = ActionButton(THROW_TEXT)
        self.action.setObjectName("action")
        self.action.setFont(make_font(19, QFont.Weight.DemiBold))
        self.action.clicked.connect(self._activate)
        layout.addWidget(self.action)

        self.cancel = ActionButton("Отмена")
        self.cancel.setObjectName("cancel")
        self.cancel.setFont(make_font(17, QFont.Weight.Medium))
        self.cancel.clicked.connect(self.reject)
        layout.addWidget(self.cancel)

        self.setTabOrder(self.action, self.cancel)
        self.action.setFocus()

        self.busy = False
        self.closed = False
        self.pending = None
        self.overlay = Overlay(self)

        for coin in self.coins:
            policy = coin.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            coin.setSizePolicy(policy)

        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.valueChanged.connect(self._tick)
        self.animation.finished.connect(self._finish)

        self.sound_enabled = True
        self.sound = load_coin_sound(self)
        self.landed.connect(self._play_landing)

    def set_sound_enabled(self, enabled: bool):
        self.sound_enabled = enabled
        if not enabled:
            self._stop_sound()

    def _play_landing(self, index):
        # One WAV contains all three contacts. Never queue a late start.
        if index != 0 or not self.sound_enabled or self.sound is None:
            return
        if self.animation.currentTime() >= LANDINGS[-1]:
            return
        try:
            if self.sound.isLoaded():
                self.sound.play()
        except (OSError, RuntimeError):
            self._stop_sound()
            self.sound = None

    def _stop_sound(self):
        if self.sound is not None:
            try:
                self.sound.stop()
            except (OSError, RuntimeError):
                self.sound = None

    def _caption(self, hexagram):
        number = hexagram["number"]
        zh, ru = self.names[number]
        return f"{number} · {zh} · {ru}"

    def _activate(self):
        if self.busy or self.closed:
            return

        if self.calculated is not None:
            self.accept()
            return

        sides, value = divination.throw_three_coins()
        self.target = tuple(sides)
        self.initial = tuple(c.side for c in self.coins)
        self.next_values = [*self.values, value]
        self.position = len(self.next_values)

        self.pending = (
            divination.calculate_three_coins(self.next_values)
            if self.position == 6 else None
        )
        self.has_related = (
            self.pending is not None
            and self.pending["relating_hexagram"] is not None
        )

        # Reset the previous timeline before enabling frame callbacks.
        duration = FINAL_END if self.pending is not None else LINE_END
        self.animation.setCurrentTime(0)
        self.animation.setDuration(duration)

        self.busy = True
        self.emitted = set()
        self.setFocus()
        self.action.setEnabled(False)
        self.layout().activate()

        self.before = snapshot(self.primary)
        states = [divination.LINE_STATES[v] for v in self.next_values]
        lines = [a for a, _ in states]
        changes = {
            i for i, (a, b) in enumerate(states, 1) if a != b
        }

        self.primary.display(lines, changes)
        self.after = snapshot(self.primary)

        if self.pending is not None:
            primary = self.pending["primary_hexagram"]
            self.primary.display(
                primary["lines"],
                self.pending["changing_lines"],
                self._caption(primary),
            )
            self.caption_image = snapshot(self.primary)

            if self.has_related:
                related = self.pending["relating_hexagram"]
                self.related.display(
                    related["lines"], (), self._caption(related)
                )
                self.related_image = snapshot(self.related)
                self.arrow_image = snapshot(self.arrow)

        self.primary.hide()
        for coin in self.coins:
            coin.hide()

        self._frame(0)
        self.overlay.setGeometry(self.rect())
        self.overlay.show()
        self.overlay.raise_()
        self.animation.start()

    def _tick(self, _value):
        if self.busy:
            self._frame(self.animation.currentTime())

    def _frame(self, t):
        frames = [
            coin_frame(t, i, start, end)
            for i, (start, end) in enumerate(
                zip(self.initial, self.target, strict=True)
            )
        ]
        self.flight, self.scale, sides = zip(*frames)

        for coin, side in zip(self.coins, sides, strict=True):
            if coin.side != side:
                coin.set_side(side)

        ease = EASE.valueForProgress
        self.line_alpha = ease(progress(t, LANDINGS[-1], LINE_END))
        transition = progress(t, LINE_END, FINAL_END)
        self.final_alpha = ease(transition)
        self.primary_x = (
            round(128 * (1 - self.final_alpha))
            if self.has_related else 128
        )
        self.related_alpha = ease(progress(transition, 0.40, 1.0))
        self.arrow_alpha = ease(progress(transition, 0.72, 1.0))

        count = self.position if t >= LANDINGS[-1] else self.position - 1
        self.counter.setText(f"{count} из 6 бросков")
        self.overlay.update()

        # Emit every crossed landing once, including skipped frames.
        for i, landing in enumerate(LANDINGS):
            if self.busy and t >= landing and i not in self.emitted:
                self.emitted.add(i)
                self.landed.emit(i, sides[i])

    def _finish(self):
        if not self.busy or self.closed:
            return

        self._frame(self.animation.duration())
        if self.closed:
            return

        self.values[:] = self.next_values
        self.calculated = self.pending

        if self.calculated is not None:
            self.primary.move(self.primary_x, 0)
            if self.has_related:
                self.related.show()
                self.arrow.show()
            self.action.setText(CONFIRM_TEXT)
            self.action.guard_confirmation()

        for coin in self.coins:
            coin.show()

        self.primary.show()
        self.overlay.hide()
        self.busy = False
        self.action.setEnabled(True)
        # Keep a deliberate move to Cancel during the throw.
        if self.focusWidget() is not self.cancel:
            self.action.setFocus()

    def keyPressEvent(self, event):
        if event.key() in ACTION_KEYS:
            event.accept()
            return
        super().keyPressEvent(event)

    def done(self, result):
        if self.closed:
            return

        if result == QDialog.DialogCode.Accepted and (
            self.busy or self.calculated is None
        ):
            return

        self.closed = True
        self.busy = False
        self.animation.stop()
        self._stop_sound()
        self.overlay.hide()
        self.pending = None
        super().done(result)

    def run(self) -> divination.DivinationResult | None:
        if self.exec() == QDialog.DialogCode.Accepted:
            return self.calculated
        return None


def run_divination(parent=None) -> divination.DivinationResult | None:
    """Show one modal session and return the confirmed result or None."""
    app = QApplication.instance()
    standalone = app is None
    if standalone:
        if sys.platform == "win32":
            # Give the standalone window its own taskbar group, separate from Python.
            from ctypes import windll

            windll.shell32.SetCurrentProcessExplicitAppUserModelID("HeavenlyOracle.Divination")
        app = QApplication(sys.argv)
    dialog = OracleDialog(parent)
    if standalone:
        app.setWindowIcon(dialog.windowIcon())
    try:
        return dialog.run()
    finally:
        dialog.deleteLater()


if __name__ == "__main__":
    run_divination()
