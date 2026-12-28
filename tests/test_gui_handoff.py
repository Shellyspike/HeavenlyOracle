"""Exercise the Codex entry point in a separate process, including Qt failures."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "oracle_gui.py"
EXAMPLE = [8, 9, 8, 7, 8, 7]


def drive_dialog(mode):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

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
        for _ in EXAMPLE:
            QTest.mouseClick(dialog.action, Qt.MouseButton.LeftButton)
        if calls != EXAMPLE or not dialog.isVisible():
            os._exit(92)
        # The sixth click must not confirm, even after the double-click guard.
        QTest.qWait(app.doubleClickInterval() + 150)
        if not dialog.isVisible():
            os._exit(93)
        if mode == "completed":
            QTest.mouseClick(dialog.action, Qt.MouseButton.LeftButton)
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
        [sys.executable, *args], cwd=ROOT, env=env, capture_output=True, timeout=30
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


@pytest.mark.parametrize("mode", ["completed", "cancelled", "crash"])
def test_dialog_exit(mode):
    pytest.importorskip("PySide6")
    result = run_script(__file__, mode)
    if mode == "crash":
        assert result.returncode == 94
        assert result.stdout == b""
        return
    assert result.returncode == 0, result.stderr
    expected = {"status": mode}
    if mode == "completed":
        expected["line_values"] = EXAMPLE
    assert json.loads(result.stdout) == expected
