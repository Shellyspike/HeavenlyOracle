"""Deterministic Qt Widgets acceptance tests for a single session."""

import json

import pytest

pytest.importorskip("PySide6", reason="Optional GUI dependency is absent")

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from heavenly_oracle import divination, gui

LEFT = Qt.MouseButton.LeftButton
ENTER = Qt.Key.Key_Return
SPACE = Qt.Key.Key_Space

SIDES = {
    6: (2, 2, 2),
    7: (3, 2, 2),
    8: (2, 3, 3),
    9: (3, 3, 3),
}

EXAMPLE = [8, 9, 8, 7, 8, 7]


@pytest.fixture(scope="session")
def app():
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    return application


@pytest.fixture
def window(app):
    dialog = gui.OracleDialog()
    dialog.show()
    dialog.activateWindow()
    dialog.action.setFocus()
    app.processEvents()
    yield dialog
    dialog.close()
    dialog.deleteLater()
    app.processEvents()


@pytest.fixture
def fixed_throws(monkeypatch):
    def install(values):
        sequence = iter(values)
        calls = []

        def throw():
            value = next(sequence)
            calls.append(value)
            return SIDES[value], value

        monkeypatch.setattr(divination, "throw_three_coins", throw)
        return calls

    return install


def finish(window):
    assert window.busy
    animation = window.animation
    animation.pause()
    animation.setCurrentTime(animation.duration())
    assert not window.busy
    assert window.overlay.isHidden()


def click_many(window, count):
    for _ in range(count):
        QTest.mouseClick(window.action, LEFT)
        finish(window)


def expire_guard(window):
    assert window.action._guard.isValid()
    window.action._guard.invalidate()


def test_window_icon(window):
    icon = window.windowIcon()
    sizes = {QSize(n, n) for n in (16, 24, 32, 48)}
    assert set(icon.availableSizes()) == sizes
    for size in sizes:
        image = icon.pixmap(size, 1.0).toImage()
        assert image.size() == size
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(size.width() // 2, size.height() // 2).alpha() == 255


def test_initial_state(window):
    assert window.size() == QSize(528, 584)
    assert window.windowTitle() == "HeavenlyOracle 天機"
    assert window.values == []
    assert window.calculated is None
    assert [coin.side for coin in window.coins] == [3, 3, 3]
    assert window.counter.text() == "0 из 6 бросков"
    assert window.primary.lines == []
    assert window.primary.caption == ""
    assert window.primary.changing == set()
    assert window.related.isHidden()
    assert window.arrow.isHidden()
    assert window.action.text() == gui.THROW_TEXT
    assert window.cancel.text() == "Отмена"
    assert not window.ducks.pixmap().isNull()

    for coin in window.coins:
        assert coin.size() == QSize(80, 80)
        assert all(renderer.isValid() for renderer in coin.renderers.values())


def test_layout_geometry(window, fixed_throws):
    fixed_throws(EXAMPLE)
    for count in range(7):
        positions = [
            coin.mapTo(window, QPoint(0, 0)) for coin in window.coins
        ]
        assert positions == [
            QPoint(118, 96), QPoint(224, 96), QPoint(330, 96)
        ]
        assert window.ducks.mapTo(window, QPoint()) == QPoint(360, 2)
        assert window.counter.pos() == QPoint(24, 190)
        assert window.primary.mapTo(window, QPoint()).y() == 230
        assert window.action.pos() == QPoint(24, 462)
        assert window.cancel.pos() == QPoint(24, 522)
        assert window.action.size() == QSize(480, 60)
        assert window.cancel.size() == QSize(480, 60)
        if count < 6:
            click_many(window, 1)


def test_six_throws_in_order(window, fixed_throws):
    calls = fixed_throws(EXAMPLE)
    expected = ["yin", "yang", "yin", "yang", "yin", "yang"]

    for count, value in enumerate(EXAMPLE, 1):
        click_many(window, 1)
        assert calls == EXAMPLE[:count]
        assert window.values == EXAMPLE[:count]
        assert tuple(coin.side for coin in window.coins) == SIDES[value]
        assert window.counter.text() == f"{count} из 6 бросков"
        assert window.primary.lines == expected[:count]
        assert window.primary.changing == ({2} if count >= 2 else set())

        if count < 6:
            assert window.calculated is None
            assert window.primary.caption == ""
            assert window.related.isHidden()
            assert window.action.text() == gui.THROW_TEXT

    assert window.calculated == divination.calculate_three_coins(EXAMPLE)
    assert window.calculated["primary_hexagram"]["number"] == 64
    assert window.calculated["relating_hexagram"]["number"] == 35
    assert window.calculated["changing_lines"] == [2]
    assert window.action.text() == gui.CONFIRM_TEXT
    assert window.isVisible()


def test_bottom_up_painting(window, fixed_throws):
    fixed_throws([8, 9, 6])
    ink = QColor(gui.INK)
    paper = QColor(gui.PAPER)

    click_many(window, 1)
    image = window.grab().toImage()
    origin = window.primary.mapTo(window, QPoint())

    def pixel(x, y):
        ratio = image.devicePixelRatio()
        return image.pixelColor(
            round((origin.x() + x) * ratio),
            round((origin.y() + y) * ratio),
        )

    assert pixel(50, 179) == ink
    assert pixel(112, 179) == paper
    assert pixel(50, 145) == paper

    click_many(window, 2)
    image = window.grab().toImage()
    assert pixel(112, 145) == ink
    assert pixel(50, 111) == ink
    assert pixel(112, 111) == paper
    assert window.primary.changing == {2, 3}

    for middle in (145, 111):
        assert any(
            pixel(x, y) == QColor(gui.BRONZE)
            for x in range(207, 222)
            for y in range(middle - 8, middle + 9)
        )


@pytest.mark.parametrize("count", range(7))
def test_zero_through_six_changes(window, fixed_throws, count):
    values = [6 if i % 2 == 0 else 9 for i in range(count)]
    values += [7] * (6 - count)
    fixed_throws(values)
    click_many(window, 6)

    expected = divination.calculate_three_coins(values)
    assert window.calculated == expected
    assert window.primary.lines == expected["primary_hexagram"]["lines"]
    assert window.primary.changing == set(range(1, count + 1))
    assert window.related.isHidden() == (count == 0)
    assert window.arrow.isHidden() == (count == 0)
    assert window.primary.x() == (0 if count else 128)

    primary = expected["primary_hexagram"]
    assert window.primary.caption == window._caption(primary)

    if count:
        related = expected["relating_hexagram"]
        assert window.related.lines == related["lines"]
        assert window.related.changing == set()
        assert window.related.caption == window._caption(related)
    else:
        assert window.related.caption == ""


def test_all_64_names_and_caption_width(window):
    data = json.loads(gui.INDEX.read_text(encoding="utf-8"))
    records = data["hexagrams"]
    assert len(records) == 64
    assert set(window.names) == set(range(1, 65))

    for record in records:
        number = record["number"]
        zh = record["name_zh"]
        ru = record["name_ru"]
        assert window.names[number] == (zh, ru)
        caption = window._caption({"number": number})
        assert caption == f"{number} · {zh} · {ru}"

        window.primary.display([], (), caption)
        layout = window.primary.caption_layout()
        assert 1 <= layout.lineCount() <= 2, caption
        for index in range(layout.lineCount()):
            line = layout.lineAt(index)
            assert line.naturalTextWidth() <= 224.1, caption


def test_names_are_read_by_number(tmp_path):
    records = [
        {"number": i, "name_zh": f"乾{i}", "name_ru": f"Имя {i}"}
        for i in range(64, 0, -1)
    ]
    path = tmp_path / "index.json"
    path.write_text(
        json.dumps({"hexagrams": records}, ensure_ascii=False),
        encoding="utf-8",
    )
    names = gui.load_names(path)
    assert names[1] == ("乾1", "Имя 1")
    assert names[64] == ("乾64", "Имя 64")


def test_explicit_confirmation_without_recalculation(
    window, fixed_throws, monkeypatch
):
    calls = fixed_throws(EXAMPLE)
    calculate = divination.calculate_three_coins
    results = []

    def tracked(values):
        result = calculate(values)
        results.append(result)
        return result

    monkeypatch.setattr(divination, "calculate_three_coins", tracked)
    click_many(window, 6)

    assert len(results) == 1
    assert window.isVisible()
    assert window.calculated is results[0]

    expire_guard(window)
    QTimer.singleShot(0, lambda: QTest.mouseClick(window.action, LEFT))
    QTimer.singleShot(2000, window.reject)
    returned = window.run()

    assert returned is results[0]
    assert len(results) == 1
    assert calls == EXAMPLE
    assert window.result() == QDialog.DialogCode.Accepted


@pytest.mark.parametrize("count", [0, 3, 6])
@pytest.mark.parametrize("method", ["button", "escape", "close"])
def test_cancellation(window, fixed_throws, count, method):
    calls = fixed_throws(EXAMPLE)
    click_many(window, count)

    def cancel():
        if method == "button":
            QTest.mouseClick(window.cancel, LEFT)
        elif method == "escape":
            QTest.keyClick(window, Qt.Key.Key_Escape)
        else:
            window.close()

    QTimer.singleShot(0, cancel)
    QTimer.singleShot(2000, window.reject)
    assert window.run() is None
    assert window.result() == QDialog.DialogCode.Rejected
    assert calls == EXAMPLE[:count]


@pytest.mark.parametrize("key", [ENTER, SPACE, Qt.Key.Key_Enter])
def test_keyboard_throw_and_confirm(window, fixed_throws, key):
    calls = fixed_throws(EXAMPLE)
    for count in range(1, 7):
        QTest.keyClick(window.action, key)
        assert len(calls) == count
        finish(window)
        assert window.isVisible()

    QTest.keyClick(window.action, key)
    assert window.result() == QDialog.DialogCode.Accepted
    assert not window.isVisible()
    assert calls == EXAMPLE


@pytest.mark.parametrize("key", [ENTER, SPACE, Qt.Key.Key_Enter])
def test_held_key_cannot_confirm(window, fixed_throws, key):
    calls = fixed_throws(EXAMPLE)
    click_many(window, 5)

    def auto_repeat(event_type):
        event = QKeyEvent(
            event_type, key, Qt.KeyboardModifier.NoModifier, "", True, 1
        )
        QApplication.sendEvent(window.action, event)

    QTest.keyPress(window.action, key)
    for _ in range(5):
        auto_repeat(QEvent.Type.KeyRelease)
        auto_repeat(QEvent.Type.KeyPress)
    assert len(calls) == 5

    QTest.keyRelease(window.action, key)
    assert calls == EXAMPLE
    finish(window)
    assert window.isVisible()

    for _ in range(5):
        auto_repeat(QEvent.Type.KeyPress)
        auto_repeat(QEvent.Type.KeyRelease)
    assert window.isVisible()
    assert calls == EXAMPLE

    QTest.keyClick(window.action, key)
    assert window.result() == QDialog.DialogCode.Accepted


def test_double_click_guard(window, fixed_throws):
    calls = fixed_throws(EXAMPLE)
    click_many(window, 5)

    QTest.mouseClick(window.action, LEFT)
    finish(window)
    assert window.action._guard_active()

    QTest.mouseDClick(window.action, LEFT)
    QTest.mouseRelease(window.action, LEFT)
    QTest.mouseClick(window.action, LEFT)

    assert window.isVisible()
    assert window.calculated is not None
    assert calls == EXAMPLE

    expire_guard(window)
    QTest.mouseClick(window.action, LEFT)
    assert window.result() == QDialog.DialogCode.Accepted
    assert calls == EXAMPLE


def test_press_during_guard_cannot_confirm_on_late_release(
    window, fixed_throws
):
    fixed_throws(EXAMPLE)
    click_many(window, 6)
    QTest.mousePress(window.action, LEFT)
    expire_guard(window)
    QTest.mouseRelease(window.action, LEFT)
    assert window.isVisible()


def test_tab_and_keyboard_cancel(window, fixed_throws):
    calls = fixed_throws(EXAMPLE)
    window.action.setFocus()
    QTest.keyClick(window.action, Qt.Key.Key_Tab)
    assert window.focusWidget() is window.cancel
    QTest.keyClick(window.cancel, ENTER)
    assert not window.isVisible()
    assert window.result() == QDialog.DialogCode.Rejected
    assert calls == []


def test_cannot_accept_incomplete_session(window, fixed_throws):
    fixed_throws(EXAMPLE)
    click_many(window, 5)
    window.accept()
    assert window.isVisible()
    assert window.calculated is None
