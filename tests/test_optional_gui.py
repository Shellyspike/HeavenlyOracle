"""Verify that the algorithm works when imports of Qt are forbidden."""

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_divination_without_pyside():
    script = """
import builtins
import sys

original_import = builtins.__import__

def guarded_import(name, *args, **kwargs):
    if name.split(".")[0] in {"PySide6", "shiboken6"}:
        raise ModuleNotFoundError(name)
    return original_import(name, *args, **kwargs)

builtins.__import__ = guarded_import

from heavenly_oracle import divination

result = divination.divine(line_values=[8, 9, 8, 7, 8, 7])
assert result["primary_hexagram"]["number"] == 64
assert result["relating_hexagram"]["number"] == 35
assert len(divination.generate_line_values()) == 6
assert not any(name.startswith("PySide6") for name in sys.modules)
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
