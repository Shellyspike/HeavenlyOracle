import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QAbstractAnimation, QRect, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from heavenly_oracle import gui, divination


SIDES = {
    6: (2, 2, 2),
    7: (2, 3, 2),
    8: (3, 2, 3),
    9: (3, 3, 3),
}


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def dialog(app):
    d = gui.OracleDialog()
    d.show()
    d.activateWindow()
    d.action.setFocus()
    app.processEvents()
    yield d
    d.close()
    d.deleteLater()
    app.processEvents()


def controlled(monkeypatch, values):
    calls = []
    sequence = iter(values)

    def throw():
        value = next(sequence)
        calls.append(value)
        return SIDES[value], value

    monkeypatch.setattr(divination, "throw_three_coins", throw)
    return calls


def start(d):
    d.action.click()
    assert d.busy
    assert d.animation.state() == QAbstractAnimation.State.Running
    d.animation.pause()
    assert d.animation.state() == QAbstractAnimation.State.Paused
    assert d.overlay.isVisible()


def finish(d):
    assert d.busy
    d.animation.setCurrentTime(d.animation.duration())
    assert not d.busy
    assert d.animation.state() == QAbstractAnimation.State.Stopped
    assert d.overlay.isHidden()


@pytest.mark.parametrize("values", [
    [7, 8, 7, 8, 7, 8],
    [6, 7, 8, 9, 7, 6],
])
def test_six_throws(dialog, monkeypatch, values):
    d = dialog
    expected = divination.calculate_three_coins(values)
    calls = controlled(monkeypatch, values)
    original = divination.calculate_three_coins
    calculations = []

    def calculate(v):
        calculations.append(list(v))
        return original(v)

    monkeypatch.setattr(divination, "calculate_three_coins", calculate)

    for n, value in enumerate(values, 1):
        start(d)
        assert not d.action.isEnabled()
        assert d.animation.duration() == (1250 if n == 6 else 750)
        assert d.values == values[:n - 1]

        d.action.click()
        d._activate()
        d.accept()
        d.done(QDialog.DialogCode.Accepted)
        QTest.keyClick(d, Qt.Key.Key_Return)
        assert d.isVisible()
        assert calls == values[:n]

        d.animation.setCurrentTime(600)
        assert tuple(c.side for c in d.coins) == SIDES[value]
        assert d.line_alpha == 0
        d.animation.setCurrentTime(675)
        assert 0 < d.line_alpha < 1
        assert not d.grab().isNull()

        if n == 6:
            assert calculations == [values]
            assert d.calculated is None
            d.animation.setCurrentTime(1000)
            assert d.line_alpha == 1
            if expected["relating_hexagram"] is not None:
                assert 0 < d.primary_x < 128
            else:
                assert d.primary_x == 128

        finish(d)
        states = [divination.LINE_STATES[v] for v in values[:n]]
        assert d.primary.lines == [a for a, _ in states]
        assert d.primary.changing == {
            i for i, (a, b) in enumerate(states, 1) if a != b
        }
        assert d.values == values[:n]
        assert d.counter.text() == f"{n} из 6 бросков"
        assert d.action.isEnabled()

    assert d.calculated == expected
    assert d.primary.caption == d._caption(expected["primary_hexagram"])
    related = expected["relating_hexagram"]
    assert d.related.isVisible() == (related is not None)
    assert d.arrow.isVisible() == (related is not None)
    assert d.primary.x() == (0 if related else 128)
    if related:
        assert d.related.lines == list(related["lines"])
        assert d.related.caption == d._caption(related)

    assert d.action.text() == gui.CONFIRM_TEXT
    QTest.mouseDClick(d.action, Qt.MouseButton.LeftButton)
    assert d.isVisible()
    QTest.mouseClick(d.action, Qt.MouseButton.LeftButton)
    assert d.isVisible()
    QTest.keyRelease(d.action, Qt.Key.Key_Space)
    assert d.isVisible()

    result = d.calculated
    QTimer.singleShot(0, lambda: QTest.keyClick(
        d.action, Qt.Key.Key_Return
    ))
    QTimer.singleShot(1000, d.reject)
    assert d.run() is result
    assert calculations == [values]
    assert calls == values


def test_landing_and_seek(dialog, monkeypatch):
    d = dialog
    controlled(monkeypatch, [7])
    events = []
    d.landed.connect(lambda i, side: events.append((i, side)))
    start(d)
    for i, t in enumerate(gui.LANDINGS):
        d.animation.setCurrentTime(t - 1)
        assert len(events) == i
        d.animation.setCurrentTime(t)
        assert events[-1] == (i, SIDES[7][i])
        assert d.scale[i] == pytest.approx(1)

    d.animation.setCurrentTime(0)
    assert [c.side for c in d.coins] == [3, 3, 3]
    finish(d)
    assert events == list(enumerate(SIDES[7]))


@pytest.mark.parametrize("method", ["cancel", "escape", "close"])
def test_cancel(dialog, monkeypatch, method):
    d = dialog
    controlled(monkeypatch, [9])
    start(d)
    d.animation.setCurrentTime(310)
    if method == "cancel":
        d.cancel.click()
    elif method == "escape":
        QTest.keyClick(d, Qt.Key.Key_Escape)
    else:
        d.close()

    assert not d.isVisible()
    assert d.result() == QDialog.DialogCode.Rejected
    assert d.animation.state() == QAbstractAnimation.State.Stopped
    assert d.calculated is None
    assert d.values == []


def test_one_key_one_throw(dialog, monkeypatch):
    d = dialog
    calls = controlled(monkeypatch, [8, 7])
    key = Qt.Key.Key_Space
    QTest.keyPress(d.action, key)
    assert calls == []
    QTest.keyRelease(d.action, key)
    assert calls == [8]
    d.animation.pause()
    QTest.keyClick(d, key)
    finish(d)
    QTest.keyRelease(d.action, key)
    assert calls == [8]


@pytest.mark.parametrize("time", [200, 675, 1000, 1230])
def test_cancel_last_throw(dialog, monkeypatch, time):
    controlled(monkeypatch, [8, 9, 8, 7, 8, 7])
    for _ in range(5):
        start(dialog)
        finish(dialog)
    start(dialog)
    dialog.animation.setCurrentTime(time)
    dialog.accept()
    assert dialog.isVisible()
    dialog.cancel.click()
    assert dialog.result() == QDialog.DialogCode.Rejected
    assert dialog.calculated is None
    assert not dialog.isVisible()
    assert dialog.animation.state() == QAbstractAnimation.State.Stopped


@pytest.mark.parametrize("values", [
    [8, 9, 8, 7, 8, 7],
    [8, 7, 8, 7, 8, 7],
])
def test_frames(dialog, monkeypatch, values):
    d = dialog
    controlled(monkeypatch, values)
    area = QRect(24, 230, 480, 232)
    ducks = QRect(360, 2, 144, 72)
    decoration = d.grab(ducks).toImage()

    def pixel(image, x, y):
        ratio = image.devicePixelRatio()
        return image.pixelColor(round(x * ratio), round(y * ratio))

    for n, value in enumerate(values, 1):
        before = d.grab(area).toImage()
        start(d)
        seek = d.animation.setCurrentTime

        seek(260)
        assert d.flight[0] == pytest.approx(0.5)
        assert d.grab(ducks).toImage() == decoration

        seek(599)
        assert d.counter.text() == f"{n - 1} из 6 бросков"

        seek(600)
        assert d.counter.text() == f"{n} из 6 бросков"
        assert tuple(c.side for c in d.coins) == SIDES[value]
        landed = d.grab(area).toImage()
        assert landed.size() == before.size()
        assert max(
            abs(a - b) for a, b in zip(
                landed.constBits(), before.constBits(), strict=True
            )
        ) <= 2

        y = (6 - n) * 34 + 9
        seek(675)
        assert d.line_alpha == pytest.approx(0.5)
        middle = d.grab(area).toImage()
        color = pixel(middle, 128 + 50, y)
        assert color != QColor(gui.PAPER)
        assert color != QColor(gui.INK)

        if n > 1:
            assert pixel(middle, 128 + 50, y + 34) == QColor(gui.INK)

        if n == 6:
            seek(750)
            assert d.line_alpha == 1
            assert d.final_alpha == 0
            assert d.primary_x == 128

            seek(950)
            assert d.related_alpha == 0

            seek(1000)
            assert d.final_alpha == pytest.approx(0.5)
            assert d.primary_x == (64 if 9 in values else 128)
            assert d.arrow_alpha == 0

            seek(1100)
            assert d.related_alpha == pytest.approx(0.5)

            seek(1110)
            assert d.arrow_alpha == 0

            seek(1180)
            assert d.arrow_alpha == pytest.approx(0.5)
            assert d.grab(ducks).toImage() == decoration

        finish(d)
        final = d.grab(area).toImage()
        x = d.primary.x()
        assert pixel(final, x + 50, y) == QColor(gui.INK)
        expected = gui.INK if value in (7, 9) else gui.PAPER
        assert pixel(final, x + 112, y) == QColor(expected)
        assert d.grab(ducks).toImage() == decoration


def test_skipped_landings(dialog, monkeypatch):
    d = dialog
    controlled(monkeypatch, [6, 9])
    events = []
    d.landed.connect(lambda i, side: events.append((i, side)))

    for value in (6, 9):
        events.clear()
        start(d)
        assert events == []
        d.animation.setCurrentTime(700)
        assert events == list(enumerate(SIDES[value]))
        d.animation.setCurrentTime(100)
        finish(d)
        assert events == list(enumerate(SIDES[value]))


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space])
def test_press_during_final_throw_cannot_confirm_on_release(dialog, monkeypatch, key):
    calls = controlled(monkeypatch, [8, 9, 8, 7, 8, 7])
    for _ in range(5):
        start(dialog)
        finish(dialog)
    start(dialog)
    dialog.animation.setCurrentTime(1000)
    QTest.keyPress(dialog.focusWidget(), key)
    finish(dialog)
    QTest.keyRelease(dialog.action, key)
    assert dialog.isVisible()
    assert len(calls) == 6
    QTest.keyClick(dialog.action, key)
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_cancel_keeps_focus_after_final_transition(dialog, monkeypatch):
    controlled(monkeypatch, [8, 9, 8, 7, 8, 7])
    for _ in range(5):
        start(dialog)
        finish(dialog)
    start(dialog)
    dialog.cancel.setFocus()
    finish(dialog)
    assert dialog.focusWidget() is dialog.cancel
    QTest.keyClick(dialog.cancel, Qt.Key.Key_Return)
    assert dialog.result() == QDialog.DialogCode.Rejected
    assert not dialog.isVisible()


def test_cancel_stops_landings(dialog, monkeypatch):
    d = dialog
    controlled(monkeypatch, [6])
    events = []
    d.landed.connect(lambda i, side: events.append((i, side)))
    start(d)
    d.animation.setCurrentTime(520)
    assert events == [(0, 2)]

    d.reject()
    d.animation.setCurrentTime(750)
    assert events == [(0, 2)]
    assert d.values == []
    assert d.calculated is None
    assert not d.busy


@pytest.mark.parametrize("initial", [2, 3])
@pytest.mark.parametrize("target", [2, 3])
@pytest.mark.parametrize("index", range(3))
def test_coin_motion(initial, target, index):
    landing = (520, 560, 600)[index]
    frames = [
        gui.coin_frame(t, index, initial, target)
        for t in range(landing + 1)
    ]
    assert frames[0] == (0, 1, initial)
    assert frames[-1] == (1, 1, target)
    assert frames[landing - 260][0] == pytest.approx(0.5)
    assert all(0.055 <= scale <= 1 for _, scale, _ in frames)
    flips = sum(
        a[2] != b[2] for a, b in zip(frames, frames[1:])
    )
    assert flips == (4 if initial == target else 5)
