#!/usr/bin/env python3
"""Create non-sensitive, token-equivalent payloads for Codex transfer tests."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import tiktoken


ROOT = Path(__file__).resolve().parents[1]


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def token_count(encoder: Any, value: Any) -> int:
    return len(encoder.encode(compact(value)))


def build_payload(chunks: int, target_tokens: int, encoder: Any) -> dict[str, Any]:
    items = [
        {
            "metadata": {
                "id": f"synthetic:{index:04d}",
                "key": f"synthetic:{index:04d}",
                "hexagram": 0,
                "source_id": "synthetic",
                "material": "synthetic",
                "layer": "transfer-test",
                "kind": "synthetic",
            },
            "text": f"SAFE_TRANSFER_MARKER_{index:04d}",
        }
        for index in range(chunks)
    ]
    result = {"chunks": items}
    base = token_count(encoder, result)
    if base > target_tokens:
        raise ValueError(f"Synthetic metadata alone uses {base} tokens, above target {target_tokens}")
    repetitions = max(0, (target_tokens - base) // chunks)
    if repetitions:
        filler = " filler" * repetitions
        for item in items:
            item["text"] += filler
    while True:
        current = token_count(encoder, result)
        if current == target_tokens:
            return result
        if current > target_tokens:
            raise ValueError(f"Could not reach exact target: overshot {target_tokens} with {current}")
        items[(target_tokens - current) % chunks]["text"] += " filler"


def split_payload(payload: dict[str, Any], encoder: Any, part_limit: int) -> list[dict[str, Any]]:
    parts: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for item in payload["chunks"]:
        candidate = current + [item]
        if current and token_count(encoder, {"chunks": candidate}) > part_limit:
            parts.append(current)
            current = [item]
        else:
            current = candidate
    if current:
        parts.append(current)
    return [
        {"part": number, "part_count": len(parts), "chunk_count": len(items), "chunks": items}
        for number, items in enumerate(parts, 1)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", type=int, required=True)
    parser.add_argument("--tokens", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--encoding", default="o200k_base")
    parser.add_argument("--part-token-limit", type=int, default=7500)
    args = parser.parse_args()

    encoder = tiktoken.get_encoding(args.encoding)
    payload = build_payload(args.chunks, args.tokens, encoder)
    destination = ROOT / args.output
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "complete.json").write_text(compact(payload), encoding="utf-8")
    parts = split_payload(payload, encoder, args.part_token_limit)
    manifest = {
        "synthetic": True,
        "encoding": args.encoding,
        "expected_chunks": args.chunks,
        "complete_tokens": token_count(encoder, payload),
        "part_count": len(parts),
        "parts": [],
    }
    for part in parts:
        path = destination / f"part-{part['part']:02d}.json"
        path.write_text(compact(part), encoding="utf-8")
        manifest["parts"].append(
            {"file": path.name, "chunks": part["chunk_count"], "tokens": token_count(encoder, part)}
        )
    (destination / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
