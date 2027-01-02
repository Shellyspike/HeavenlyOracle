"""Exercise the Codex entry point in a separate process, including Qt failures."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "oracle_gui.py"
EXAMPLE = [8, 9, 8, 7, 8, 7]


def drive_dialog(mode):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog

    app = QApplication([])
    sides = {7: (3, 2, 2), 8: (2, 3, 3), 9: (3, 3, 3)}
    calls = []

    def throw():
        if len(calls) >= 6:
            os._exit(90)
        value = EXAMPLE[len(calls)]
        calls.append(value)
        return sides[value], value

    def interact():
        from heavenly_oracle import divination

        dialog = app.activeModalWidget()
        if not dialog or not dialog.isVisible():
            os._exit(91)
        divination.throw_three_coins = throw

        def click():
            QTest.mouseClick(dialog.action, Qt.MouseButton.LeftButton)

        for number, value in enumerate(EXAMPLE, 1):
            click()
            if (
                calls != EXAMPLE[:number]
                or not dialog.busy
                or dialog.action.isEnabled()
                or dialog.calculated is not None
                or dialog.values != EXAMPLE[:number - 1]
            ):
                os._exit(96)

            # A second click must neither throw nor confirm.
            click()
            if (
                calls != EXAMPLE[:number]
                or not dialog.busy
                or not dialog.isVisible()
            ):
                os._exit(97)

            animation = dialog.animation
            if number == 6:
                animation.setCurrentTime(animation.duration() // 2)
                dialog.accept()
                dialog.done(QDialog.DialogCode.Accepted)
                if (
                    not dialog.isVisible()
                    or not dialog.busy
                    or dialog.calculated is not None
                    or dialog.values != EXAMPLE[:5]
                    or calls != EXAMPLE
                ):
                    os._exit(98)

                if mode == "cancel_during_sixth":
                    dialog.close()
                    if (
                        dialog.isVisible()
                        or dialog.busy
                        or dialog.pending is not None
                        or dialog.calculated is not None
                        or dialog.values != EXAMPLE[:5]
                    ):
                        os._exit(99)
                    return

            if number == 1 and mode == "completed":
                # Exercise the actual Qt animation clock once.
                deadline = time.monotonic() + 4
                while dialog.busy and time.monotonic() < deadline:
                    QTest.qWait(20)
            else:
                animation.setCurrentTime(animation.duration())

            if (
                dialog.busy
                or not dialog.action.isEnabled()
                or dialog.values != EXAMPLE[:number]
                or tuple(c.side for c in dialog.coins) != sides[value]
                or (dialog.calculated is not None) != (number == 6)
            ):
                os._exit(100)

        if calls != EXAMPLE or not dialog.isVisible():
            os._exit(92)

        # Confirmation must remain guarded immediately after landing.
        click()
        if not dialog.isVisible():
            os._exit(101)

        # The sixth click must not confirm after the guard expires.
        QTest.qWait(app.doubleClickInterval() + 150)
        if not dialog.isVisible():
            os._exit(93)

        if mode == "completed":
            click()
        elif mode == "cancelled":
            dialog.close()
        elif mode == "crash":
            os._exit(94)

    QTimer.singleShot(100, interact)
    runpy.run_path(str(SCRIPT), run_name="__main__")


def run_script(*args):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run(
        [sys.executable, *args], cwd=ROOT, env=env, capture_output=True, timeout=15
    )


def test_missing_qt():
    result = run_script("-S", str(SCRIPT))
    assert result.returncode != 0
    assert result.stdout == b""
    assert b"requirements-gui.txt" in result.stderr


if __name__ == "__main__":
    drive_dialog(sys.argv[1])
    raise SystemExit(95)


import pytest


@pytest.mark.parametrize(
    "mode", ["completed", "cancelled", "cancel_during_sixth", "crash"]
)
def test_dialog_exit(mode):
    pytest.importorskip("PySide6")
    result = run_script(__file__, mode)
    if mode == "crash":
        assert result.returncode == 94
        assert result.stdout == b""
        return
    assert result.returncode == 0, result.stderr
    status = "cancelled" if mode == "cancel_during_sixth" else mode
    expected = {"status": status}
    if mode == "completed":
        expected["line_values"] = EXAMPLE
    assert json.loads(result.stdout) == expected
