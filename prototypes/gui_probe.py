"""Minimal Windows GUI feasibility probe for Codex."""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--result-file",
        type=Path,
        default=Path(__file__).with_name("gui_probe_result.json"),
        help="Path where the final JSON result is written.",
    )
    return parser


class ProbeWindow:
    def __init__(self, root: tk.Tk, result_file: Path) -> None:
        self.root = root
        self.result_file = result_file
        self.values: list[int] | None = None
        self.finished = False

        root.title("Небесная канцелярия")
        root.geometry("420x240")
        root.minsize(360, 220)
        root.protocol("WM_DELETE_WINDOW", self.cancel)

        frame = ttk.Frame(root, padding=24)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="Проверка графического окна",
            font=("Segoe UI", 14, "bold"),
        ).pack(pady=(0, 18))

        self.result_var = tk.StringVar(value="Монеты ещё не брошены")
        ttk.Label(frame, textvariable=self.result_var, font=("Segoe UI", 12)).pack(
            pady=(0, 18)
        )

        buttons = ttk.Frame(frame)
        buttons.pack()
        ttk.Button(buttons, text="Бросить монеты", command=self.throw_coins).pack(
            side="left", padx=6
        )
        ttk.Button(buttons, text="Завершить", command=self.complete).pack(
            side="left", padx=6
        )

        ttk.Label(
            frame,
            text="Крестик окна завершает тест со статусом cancelled",
            foreground="#666666",
        ).pack(pady=(22, 0))

    def throw_coins(self) -> None:
        self.values = [random.choice((2, 3)) for _ in range(3)]
        self.result_var.set("Результат: " + ", ".join(map(str, self.values)))

    def complete(self) -> None:
        self.finish("completed")

    def cancel(self) -> None:
        self.finish("cancelled")

    def finish(self, status: str) -> None:
        if self.finished:
            return
        self.finished = True
        result = {
            "status": status,
            "values": self.values,
            "completed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        self.result_file.parent.mkdir(parents=True, exist_ok=True)
        self.result_file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(result, ensure_ascii=False), flush=True)
        self.root.destroy()


def main() -> int:
    args = build_parser().parse_args()
    root = tk.Tk()
    ProbeWindow(root, args.result_file)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
