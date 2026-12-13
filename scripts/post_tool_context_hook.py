#!/usr/bin/env python3
"""Return a UTF-8 text file as PostToolUse additional developer context."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("context_file", type=Path)
    args = parser.parse_args()

    # Consume and validate the event envelope even though this reproducibility
    # helper does not need fields from the triggering tool call.
    event = json.load(sys.stdin)
    if event.get("hook_event_name") != "PostToolUse":
        raise SystemExit("expected a PostToolUse event")

    additional_context = args.context_file.read_text(encoding="utf-8")
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": additional_context,
            }
        },
        sys.stdout,
        ensure_ascii=False,
        separators=(",", ":"),
    )


if __name__ == "__main__":
    main()
