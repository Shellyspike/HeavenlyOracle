#!/usr/bin/env python3
"""Measure current Q8 retrieval on every three-coin result (issue 18)."""

import argparse
import hashlib
import itertools
import json
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import tiktoken

from measure_retrieval_context import compact_json, summarize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from heavenly_oracle.divination import calculate_three_coins
from heavenly_oracle.retrieval import Corpus

FORMATS = ("text", "basic", "full")
SCENARIOS = ("all", "main", "main_catalog", "catalog_only")
BASIC_FIELDS = ("id", "key", "related_keys", "source_id", "source", "author",
                "material", "layer", "kind", "locator")


def load(public, private):
    paths = [public] + ([private] if private else [])
    corpus = Corpus.load(public, private)
    index = {}
    for path in paths:
        for record in json.loads(path.read_text(encoding="utf-8-sig"))["records"]:
            index[record["id"]] = record
    extracted = {record["id"]: record for record in corpus.extract(corpus.ids)}
    assert len(extracted) == len(index) == len(corpus)
    return corpus, index, extracted, paths


def selections(corpus, values):
    calculation = calculate_three_coins(values)
    plan = corpus.plan(calculation)
    main = tuple(sorted(plan.initial_ids))
    additional = tuple(sorted(plan.additional_ids))
    assert not set(main).intersection(additional)
    all_ids = tuple(sorted((*main, *additional)))
    return calculation, {
        "all": (all_ids, ()),
        "main": (main, ()),
        "main_catalog": (main, additional),
        "catalog_only": ((), additional),
    }


def representations(index, extracted):
    chunks = {fmt: {} for fmt in FORMATS}
    catalogs = {fmt: {} for fmt in FORMATS}
    for record_id, record in extracted.items():
        basic = {key: record[key] for key in BASIC_FIELDS if key in record}
        catalog = {key: value for key, value in basic.items() if key != "locator"}
        full = {**basic, **index[record_id]}
        full_catalog = {key: value for key, value in full.items()
                        if key not in ("locator", "file", "anchor")}
        chunks["text"][record_id] = compact_json({"text": record["text"]})
        chunks["basic"][record_id] = compact_json({"metadata": basic, "text": record["text"]})
        chunks["full"][record_id] = compact_json({"metadata": full, "text": record["text"]})
        catalogs["text"][record_id] = compact_json(record_id)
        catalogs["basic"][record_id] = compact_json(catalog)
        catalogs["full"][record_id] = compact_json(full_catalog)
    return chunks, catalogs


def serialize(chunks, catalogs, scenario, main, additional, fmt):
    parts = []
    if scenario in ("main_catalog", "catalog_only"):
        parts.append('"additional":[' + ','.join(catalogs[fmt][key] for key in additional) + ']')
    if scenario != "catalog_only":
        parts.append('"chunks":[' + ','.join(chunks[fmt][key] for key in main) + ']')
    return '{' + ','.join(parts) + '}'


def measure(corpus, index, extracted, paths, encoding):
    encoder = tiktoken.get_encoding(encoding)
    chunks, catalogs = representations(index, extracted)

    @lru_cache(maxsize=16384)
    def size(scenario, main, additional, fmt):
        text = serialize(chunks, catalogs, scenario, main, additional, fmt)
        return len(text), len(encoder.encode(text, disallowed_special=()))

    rows = defaultdict(list)
    for values in itertools.product((6, 7, 8, 9), repeat=6):
        calculation, scenarios = selections(corpus, values)
        for fmt in FORMATS:
            for scenario, (main, additional) in scenarios.items():
                characters, tokens = size(scenario, main, additional, fmt)
                row = {
                    "combination": "-".join(map(str, values)),
                    "chunks": len(main), "catalog_entries": len(additional),
                    "unique_records": len(main) + len(additional),
                    "characters": characters, "tokens": tokens,
                }
                if scenario == "main_catalog":
                    base_chars, base_tokens = size("main", main, (), fmt)
                    row.update(added_characters=characters - base_chars, added_tokens=tokens - base_tokens)
                rows[f"{scenario}/{fmt}"].append(row)
    summary = {key: {metric: summarize(group, metric) for metric in group[0] if metric != "combination"}
               for key, group in rows.items()}
    return {"conditions": {"record_count": len(corpus), "encoding": encoding,
                           "tiktoken_version": tiktoken.__version__, "combination_count": 4096,
                           "index_sha256": [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths],
                           "line_order": "bottom_up", "selection": "Corpus.plan default policy"},
            "summary": summary, "rows": dict(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, default=ROOT / "knowledge/index.json")
    parser.add_argument("--private", type=Path)
    parser.add_argument("--encoding", default="o200k_base")
    parser.add_argument("--output", type=Path, default=ROOT / "results/issue18-q8-measurements.json")
    args = parser.parse_args()
    corpus, index, extracted, paths = load(args.public, args.private)
    report = measure(corpus, index, extracted, paths, args.encoding)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Measured {len(corpus)} records, 4096 combinations, 12 groups")


if __name__ == "__main__":
    main()
