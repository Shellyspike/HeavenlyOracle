"""Run one optional dialog for Codex. Only a confirmed result carries lines."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def main() -> int:
    try:
        from heavenly_oracle.gui import run_divination
    except ImportError:
        print("Cannot load the GUI. Check requirements-gui.txt.", file=sys.stderr)
        return 1

    try:
        result = run_divination()
        if result is None:
            response = {"status": "cancelled"}
        else:
            values = result["line_values"]
            if len(values) != 6 or any(
                type(v) is not int or v not in range(6, 10) for v in values
            ):
                raise ValueError("Invalid line values")
            response = {"status": "completed", "line_values": values}
    except Exception as exc:
        print(f"GUI failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    print(json.dumps(response), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
