"""Optional Qt Widgets interface for three-coin divination."""

import json
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt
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


class OracleDialog(QDialog):
    """A single divination session with an explicit confirmation step."""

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

    def _caption(self, hexagram):
        number = hexagram["number"]
        zh, ru = self.names[number]
        return f"{number} · {zh} · {ru}"

    def _activate(self):
        if self.calculated is not None:
            self.accept()
            return

        coins, value = divination.throw_three_coins()
        for widget, side in zip(self.coins, coins, strict=True):
            widget.set_side(side)

        self.values.append(value)
        self.counter.setText(f"{len(self.values)} из 6 бросков")

        if len(self.values) < 6:
            states = [divination.LINE_STATES[v] for v in self.values]
            changing = [
                i for i, (before, after) in enumerate(states, 1)
                if before != after
            ]
            self.primary.display(
                [before for before, _ in states], changing
            )
            return

        result = divination.calculate_three_coins(self.values)
        self.calculated = result
        primary = result["primary_hexagram"]
        related = result["relating_hexagram"]

        self.primary.display(
            primary["lines"], result["changing_lines"], self._caption(primary)
        )
        if related is not None:
            self.primary.move(0, 0)
            self.related.display(related["lines"], (), self._caption(related))
            self.related.show()
            self.arrow.show()

        self.action.setText(CONFIRM_TEXT)
        self.action.guard_confirmation()

    def keyPressEvent(self, event):
        if event.key() in ACTION_KEYS:
            event.accept()
            return
        super().keyPressEvent(event)

    def accept(self):
        if self.calculated is not None:
            super().accept()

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
