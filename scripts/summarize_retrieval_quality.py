#!/usr/bin/env python3
"""Summarize private issue 18 responses without exporting their content."""

import json
import statistics
from pathlib import Path

import tiktoken

from measure_retrieval_context_q8 import BASIC_FIELDS, ROOT, load


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def chunk(record):
    return {"metadata": {key: value for key, value in record.items() if key != "text"},
            "text": record["text"]}


def catalog(record):
    return {key: value for key, value in record.items() if key not in ("locator", "text")}


def context_tokens(encoder, material):
    return len(encoder.encode(compact(material), disallowed_special=()))


def main():
    directory = ROOT / "results/issue18-quality"
    corpus, _, _, _ = load(ROOT / "knowledge/index.json", ROOT / "knowledge_private/index.json")
    encoder = tiktoken.get_encoding("o200k_base")
    rows = []
    for path in sorted(directory.glob("summary-*.json")):
        summary = read(path)
        number = summary["case"]
        case = read(directory / f"case-{number:02d}.json")
        initial = set(case["initial_ids"])
        for scenario, metrics in summary["scenarios"].items():
            row = {"case": number, "scenario": scenario, **metrics}
            if metrics["status"] != "completed":
                rows.append(row)
                continue
            texts = case["materials"] if scenario == "A" else [
                record for record in case["materials"] if record["id"] in initial]
            base = {"chunks": [chunk(record) for record in texts]}
            if scenario == "C":
                base["additional"] = [catalog(record) for record in case["materials"] if record["id"] not in initial]
            row["initial_material_tokens"] = context_tokens(encoder, base)
            seen = set(record["id"] for record in texts)
            fetched = []
            for path_query in sorted(directory.glob(f"query-{number:02d}-{scenario}-*.json")):
                query = read(path_query)
                items = corpus.fetch(ids=query.get("ids"), keys=query.get("keys"))
                for item in items:
                    if item["id"] not in seen:
                        seen.add(item["id"])
                        record = {key: item[key] for key in (*BASIC_FIELDS, "text") if key in item}
                        fetched.append(chunk(record))
            row["additional_material_tokens"] = context_tokens(encoder, {"chunks": fetched}) if fetched else 0
            response = read(directory / f"run-{number:02d}-{scenario}-{metrics['backend_calls']}-response.json")["result"]
            answer = json.loads(response[response.index("{"):response.rindex("}") + 1])["answer"]
            row["output_tokens_estimated"] = len(encoder.encode(answer, disallowed_special=()))
            evaluation = summary.get("evaluation") or {}
            if evaluation.get("status") == "completed":
                row.update(evaluation["scenarios"][scenario])
            rows.append(row)

    aggregate = {}
    for scenario in ("A", "B", "C"):
        selected = [row for row in rows if row["scenario"] == scenario and row["status"] == "completed"]
        scored = [row for row in selected if row.get("score") is not None]
        aggregate[scenario] = {"completed": len(selected), "scored": len(scored),
                               "delivery_checks_passed": sum(row["delivery_marker_check"] is True for row in selected)}
        if selected:
            for metric in ("initial_material_tokens", "additional_material_tokens", "output_tokens_estimated",
                           "server_seconds", "additional_requests", "additional_records"):
                values = [row[metric] for row in selected]
                aggregate[scenario][metric] = {"sum": sum(values), "median": statistics.median(values),
                                               "mean": statistics.mean(values), "max": max(values)}
        if scored:
            aggregate[scenario]["mean_score"] = statistics.mean(row["score"] for row in scored)
            aggregate[scenario]["critical_errors"] = sum(row["critical_error_count"] or 0 for row in scored)
    paired = {}
    for scenario in ("B", "C"):
        differences = []
        for number in range(1, 12):
            scores = {row["scenario"]: row["score"] for row in rows
                      if row["case"] == number and row.get("score") is not None}
            if "A" in scores and scenario in scores:
                differences.append(scores[scenario] - scores["A"])
        if differences:
            paired[scenario] = {"count": len(differences), "mean_difference": statistics.mean(differences),
                                "within_two_points": sum(value >= -2 for value in differences)}
    result = {"rows": rows, "aggregate": aggregate, "paired": paired}
    (directory / "aggregate.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"aggregate": aggregate, "paired": paired}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
