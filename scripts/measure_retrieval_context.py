#!/usr/bin/env python3
"""Measure retrieval payloads for all 4**6 three-coin line combinations.

The script reads the public and private knowledge indexes, but writes only
aggregate measurements and record identifiers. It never writes chunk text to
the report. Optional payload exports belong under the ignored results/ tree.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import tiktoken


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INDEXES = (Path("knowledge/index.json"), Path("knowledge_private/index.json"))
FORMATS = ("text", "basic", "full")
BASIC_FIELDS = (
    "id",
    "key",
    "hexagram",
    "source_id",
    "author",
    "material",
    "layer",
    "kind",
    "line",
    "special",
)


@dataclass(frozen=True)
class Chunk:
    record: dict[str, Any]
    text: str
    access: str


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def extract_anchor_text(path: Path, anchor: str) -> str:
    markdown = path.read_text(encoding="utf-8")
    marker = f'<a id="{anchor}"></a>'
    start = markdown.find(marker)
    if start < 0:
        raise ValueError(f"Anchor {anchor!r} not found in {path}")
    start += len(marker)
    end = markdown.find('<a id="', start)
    section = markdown[start : end if end >= 0 else None].strip()
    lines = section.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines or not lines[0].lstrip().startswith("#"):
        raise ValueError(f"Expected a Markdown heading after {anchor!r} in {path}")
    lines.pop(0)
    return "\n".join(lines).strip()


def load_chunks(index_paths: Iterable[Path]) -> tuple[list[Chunk], dict[tuple[int, ...], int]]:
    chunks: list[Chunk] = []
    lines_to_hexagram: dict[tuple[int, ...], int] = {}
    seen_ids: set[str] = set()
    for relative_index in index_paths:
        index_path = ROOT / relative_index
        index = json.loads(index_path.read_text(encoding="utf-8"))
        access = index["access"]
        for hexagram in index["hexagrams"]:
            key = tuple(hexagram["lines_bottom_up"])
            number = hexagram["number"]
            previous = lines_to_hexagram.setdefault(key, number)
            if previous != number:
                raise ValueError(f"Conflicting hexagram mapping for {key}: {previous}, {number}")
        base = index_path.parent
        for record in index["records"]:
            if record["id"] in seen_ids:
                raise ValueError(f"Duplicate record id across indexes: {record['id']}")
            seen_ids.add(record["id"])
            text = extract_anchor_text(base / record["file"], record["anchor"])
            chunks.append(Chunk(record=record, text=text, access=access))
    if len(lines_to_hexagram) != 64:
        raise ValueError(f"Expected 64 binary hexagram patterns, got {len(lines_to_hexagram)}")
    return chunks, lines_to_hexagram


def payload(chunks: list[Chunk], format_name: str) -> str:
    if format_name == "text":
        body = [{"text": chunk.text} for chunk in chunks]
    elif format_name == "basic":
        body = []
        for chunk in chunks:
            metadata = {field: chunk.record[field] for field in BASIC_FIELDS if field in chunk.record}
            body.append({"metadata": metadata, "text": chunk.text})
    elif format_name == "full":
        body = [{"metadata": chunk.record, "text": chunk.text} for chunk in chunks]
    else:
        raise ValueError(f"Unknown format: {format_name}")
    return compact_json({"chunks": body})


def select_chunks(
    by_hexagram: dict[int, list[Chunk]],
    original: int,
    derived: int,
    changing_lines: tuple[int, ...],
    scenario: str,
) -> list[Chunk]:
    if scenario == "original_all":
        candidates = [chunk for chunk in by_hexagram[original] if chunk.record.get("scope") != "book"]
    elif scenario == "focused":
        candidates = []
        for number in {original, derived}:
            candidates.extend(
                chunk
                for chunk in by_hexagram[number]
                if chunk.record.get("scope") != "book" and chunk.record["kind"] in {"judgment", "hexagram"}
            )
        candidates.extend(
            chunk
            for chunk in by_hexagram[original]
            if chunk.record.get("scope") != "book"
            and chunk.record["kind"] == "line"
            and chunk.record.get("line") in changing_lines
        )
    elif scenario == "both_all":
        candidates = [
            chunk
            for number in {original, derived}
            for chunk in by_hexagram[number]
            if chunk.record.get("scope") != "book"
        ]
    else:
        raise ValueError(f"Unknown scenario: {scenario}")
    return sorted({chunk.record["id"]: chunk for chunk in candidates}.values(), key=lambda c: c.record["id"])


def percentile_nearest_rank(values: list[int], percentile: float) -> int:
    ordered = sorted(values)
    return ordered[math.ceil(percentile * len(ordered)) - 1]


def summarize(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    values = [row[metric] for row in rows]
    maximum = max(values)
    max_cases = [row["combination"] for row in rows if row[metric] == maximum]
    median_value = statistics.median(values)
    median_case = min(rows, key=lambda row: (abs(row[metric] - median_value), row[metric], row["combination"]))
    return {
        "median": median_value,
        "p95_nearest_rank": percentile_nearest_rank(values, 0.95),
        "maximum": maximum,
        "maximum_combinations": max_cases,
        "representative_median_combination": median_case["combination"],
    }


def measure(index_paths: tuple[Path, ...], encoding_name: str) -> dict[str, Any]:
    chunks, mapping = load_chunks(index_paths)
    encoder = tiktoken.get_encoding(encoding_name)
    by_hexagram: dict[int, list[Chunk]] = defaultdict(list)
    for chunk in chunks:
        by_hexagram[chunk.record["hexagram"]].append(chunk)

    scenarios = ("original_all", "focused", "both_all")
    rows_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for values in itertools.product((6, 7, 8, 9), repeat=6):
        original_lines = tuple(0 if value in (6, 8) else 1 for value in values)
        derived_lines = tuple(
            (1 - original_lines[index]) if value in (6, 9) else original_lines[index]
            for index, value in enumerate(values)
        )
        original = mapping[original_lines]
        derived = mapping[derived_lines]
        changing = tuple(index + 1 for index, value in enumerate(values) if value in (6, 9))
        combination = "-".join(map(str, values))
        for scenario in scenarios:
            selected = select_chunks(by_hexagram, original, derived, changing, scenario)
            for format_name in FORMATS:
                serialized = payload(selected, format_name)
                rows_by_key[(scenario, format_name)].append(
                    {
                        "combination": combination,
                        "original_hexagram": original,
                        "derived_hexagram": derived,
                        "changing_lines": list(changing),
                        "chunks": len(selected),
                        "characters": len(serialized),
                        "tokens": len(encoder.encode(serialized)),
                    }
                )

    summaries: dict[str, Any] = {}
    for (scenario, format_name), rows in rows_by_key.items():
        summaries[f"{scenario}/{format_name}"] = {
            metric: summarize(rows, metric) for metric in ("chunks", "characters", "tokens")
        }
    return {
        "conditions": {
            "index_paths": [path.as_posix() for path in index_paths],
            "index_sha256": {
                path.as_posix(): hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in index_paths
            },
            "record_count": len(chunks),
            "combination_count": 4**6,
            "line_order": "bottom_up",
            "encoding": encoding_name,
            "tiktoken_version": getattr(tiktoken, "__version__", "unknown"),
            "formats": {
                "text": "compact JSON: {chunks:[{text}]} without record metadata",
                "basic": f"compact JSON with metadata fields: {', '.join(BASIC_FIELDS)} when present",
                "full": "compact JSON with the complete record object from the index",
            },
            "selection": {
                "original_all": "all non-book records of the original hexagram",
                "focused": "judgment and hexagram records of original and derived hexagrams, plus line records for changing lines of the original hexagram",
                "both_all": "all non-book records of original and derived hexagrams",
                "deduplication": "record id",
            },
        },
        "summary": summaries,
        "rows": {f"{scenario}/{format_name}": rows for (scenario, format_name), rows in rows_by_key.items()},
    }


def export_case(
    index_paths: tuple[Path, ...],
    combination: str,
    scenario: str,
    format_name: str,
    destination: Path,
) -> None:
    chunks, mapping = load_chunks(index_paths)
    by_hexagram: dict[int, list[Chunk]] = defaultdict(list)
    for chunk in chunks:
        by_hexagram[chunk.record["hexagram"]].append(chunk)
    values = tuple(int(value) for value in combination.split("-"))
    if len(values) != 6 or any(value not in (6, 7, 8, 9) for value in values):
        raise ValueError("Combination must contain six bottom-up values from 6, 7, 8, 9")
    original_lines = tuple(0 if value in (6, 8) else 1 for value in values)
    derived_lines = tuple(
        (1 - original_lines[index]) if value in (6, 9) else original_lines[index]
        for index, value in enumerate(values)
    )
    changing = tuple(index + 1 for index, value in enumerate(values) if value in (6, 9))
    selected = select_chunks(by_hexagram, mapping[original_lines], mapping[derived_lines], changing, scenario)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(payload(selected, format_name), encoding="utf-8")


def export_case_parts(
    index_paths: tuple[Path, ...],
    combination: str,
    scenario: str,
    format_name: str,
    destination: Path,
    encoding_name: str,
    token_limit: int,
) -> None:
    temporary = destination / "complete.json"
    export_case(index_paths, combination, scenario, format_name, temporary)
    complete = json.loads(temporary.read_text(encoding="utf-8"))["chunks"]
    temporary.unlink()
    encoder = tiktoken.get_encoding(encoding_name)
    parts: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for item in complete:
        candidate = current + [item]
        if current and len(encoder.encode(compact_json({"chunks": candidate}))) > token_limit:
            parts.append(current)
            current = [item]
        else:
            current = candidate
        if len(encoder.encode(compact_json({"chunks": current}))) > token_limit:
            raise ValueError(f"One chunk exceeds the part token limit: {item.get('metadata', {}).get('id')}")
    if current:
        parts.append(current)
    destination.mkdir(parents=True, exist_ok=True)
    manifest = {
        "combination": combination,
        "scenario": scenario,
        "format": format_name,
        "encoding": encoding_name,
        "token_limit": token_limit,
        "expected_chunks": len(complete),
        "part_count": len(parts),
        "parts": [],
    }
    for number, items in enumerate(parts, 1):
        serialized = compact_json({"part": number, "part_count": len(parts), "chunks": items})
        part_path = destination / f"part-{number:02d}.json"
        part_path.write_text(serialized, encoding="utf-8")
        manifest["parts"].append(
            {
                "file": part_path.name,
                "chunks": len(items),
                "tokens": len(encoder.encode(serialized)),
                "first_id": items[0].get("metadata", {}).get("id"),
                "last_id": items[-1].get("metadata", {}).get("id"),
            }
        )
    (destination / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--encoding", default="o200k_base")
    parser.add_argument("--output", type=Path, default=Path("results/retrieval_context_measurements.json"))
    parser.add_argument("--export-combination")
    parser.add_argument("--export-scenario", choices=("original_all", "focused", "both_all"))
    parser.add_argument("--export-format", choices=FORMATS, default="basic")
    parser.add_argument("--export-output", type=Path)
    parser.add_argument("--export-part-token-limit", type=int)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.export_combination:
        if not args.export_scenario or not args.export_output:
            raise SystemExit("--export-combination requires --export-scenario and --export-output")
        if args.export_part_token_limit:
            export_case_parts(
                DEFAULT_INDEXES,
                args.export_combination,
                args.export_scenario,
                args.export_format,
                ROOT / args.export_output,
                args.encoding,
                args.export_part_token_limit,
            )
        else:
            export_case(
                DEFAULT_INDEXES,
                args.export_combination,
                args.export_scenario,
                args.export_format,
                ROOT / args.export_output,
            )
        return
    report = measure(DEFAULT_INDEXES, args.encoding)
    destination = ROOT / args.output
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {destination}")


if __name__ == "__main__":
    main()
