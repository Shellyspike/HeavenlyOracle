"""Exercise the actual dialog timeline without relying on speakers."""

import wave
from unittest.mock import Mock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QDialog

from heavenly_oracle import divination, gui


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def effect(monkeypatch):
    sound = Mock()
    sound.isLoaded.return_value = True
    monkeypatch.setattr(gui, "load_coin_sound", lambda parent: sound)
    return sound


@pytest.fixture
def dialog(app, effect):
    window = gui.OracleDialog()
    window.show()
    yield window
    window.close()
    window.deleteLater()
    app.processEvents()


def throw(dialog, *times):
    dialog.action.click()
    dialog.animation.pause()
    for t in times:
        dialog.animation.setCurrentTime(t)


def test_one_play_per_throw(dialog, effect):
    calls = []
    effect.play.side_effect = lambda: calls.append(dialog.animation.currentTime())
    first, second, third = gui.LANDINGS
    for i in range(6):
        throw(dialog, first - 1)
        assert len(calls) == i
        dialog.animation.setCurrentTime(first)
        assert calls == [first] * (i + 1)
        for t in (second, third, dialog.animation.duration()):
            dialog.animation.setCurrentTime(t)
        assert dialog.position == i + 1
    dialog.action.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert calls == [first] * 6
    effect.stop.assert_called_once()


def test_skipped_frames_and_late_loading(dialog, effect):
    throw(dialog, 570, 580, 750)
    effect.play.assert_called_once()
    throw(dialog, 700, 750)
    effect.play.assert_called_once()
    effect.isLoaded.return_value = False
    throw(dialog, 520)
    effect.isLoaded.return_value = True
    dialog.animation.setCurrentTime(750)
    effect.play.assert_called_once()


@pytest.mark.parametrize("exit_method", ["cancel", "close", "reject"])
@pytest.mark.parametrize("time", [510, 530])
def test_interrupt(dialog, effect, exit_method, time):
    throw(dialog, time)
    if exit_method == "cancel":
        dialog.cancel.click()
    else:
        getattr(dialog, exit_method)()
    dialog.animation.setCurrentTime(750)
    effect.stop.assert_called_once()
    assert effect.play.call_count == int(time >= gui.LANDINGS[0])
    assert dialog.closed and dialog.calculated is None


def test_disable_during_throw(dialog, effect):
    throw(dialog, 520)
    dialog.set_sound_enabled(False)
    effect.stop.assert_called_once()
    dialog.animation.setCurrentTime(750)
    throw(dialog, 520)
    dialog.set_sound_enabled(True)
    dialog.animation.setCurrentTime(750)
    effect.play.assert_called_once()
    throw(dialog, 520)
    assert effect.play.call_count == 2


@pytest.mark.parametrize("failure", ["device", "load", "play", "stop"])
def test_audio_failure_keeps_result(dialog, effect, monkeypatch, failure):
    values = [6, 9, 7, 8, 8, 7]
    outcomes = iter(values)

    def toss():
        value = next(outcomes)
        return (2,) * (9 - value) + (3,) * (value - 6), value

    monkeypatch.setattr(divination, "throw_three_coins", toss)
    if failure == "device":
        dialog.sound = None
    elif failure == "load":
        effect.isLoaded.return_value = False
    else:
        getattr(effect, failure).side_effect = RuntimeError("Audio unavailable")
    for i in range(6):
        throw(dialog, 520, 1250 if i == 5 else 750)
    dialog.action.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.calculated == divination.calculate_three_coins(values)


def test_preload_and_missing_device(app, monkeypatch):
    multimedia = pytest.importorskip("PySide6.QtMultimedia")
    devices = Mock()
    output = devices.defaultAudioOutput.return_value
    factory = Mock()
    monkeypatch.setattr(multimedia, "QMediaDevices", devices)
    monkeypatch.setattr(multimedia, "QSoundEffect", factory)
    output.isNull.return_value = True
    assert gui.load_coin_sound(app) is None
    factory.assert_not_called()
    output.isNull.return_value = False
    assert gui.load_coin_sound(app) is factory.return_value
    factory.return_value.setSource.assert_called_once_with(
        QUrl.fromLocalFile(str(gui.ASSETS / "coin-drop.wav"))
    )
    factory.side_effect = RuntimeError("Backend unavailable")
    assert gui.load_coin_sound(app) is None


def test_missing_recording(app, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "ASSETS", tmp_path)
    assert gui.load_coin_sound(app) is None


def test_qt_decodes_effect(app):
    multimedia = pytest.importorskip("PySide6.QtMultimedia")
    if multimedia.QMediaDevices.defaultAudioOutput().isNull():
        pytest.skip("No audio output for the Qt backend")
    from PySide6.QtTest import QTest

    parent = QDialog()
    effect = gui.load_coin_sound(parent)
    assert effect is not None
    for _ in range(100):
        if effect.status() != multimedia.QSoundEffect.Status.Loading:
            break
        QTest.qWait(20)
    assert effect.isLoaded()
    assert not effect.isPlaying()


def test_coin_recording():
    with wave.open(str(gui.ASSETS / "coin-drop.wav")) as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 48000
        assert audio.getnframes() == 11280
        samples = memoryview(audio.readframes(audio.getnframes())).cast("h")
    assert max(map(abs, samples)) < 32767
    for landing in gui.LANDINGS:
        offset = (landing - gui.LANDINGS[0]) * 48
        assert max(map(abs, samples[offset:offset + 480])) > 4000
    assert max(map(abs, samples[-240:])) < 256
