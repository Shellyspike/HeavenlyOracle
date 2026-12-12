"""Verify the Legge corpus and compare it with the independent annotation."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256

from check_zhouyi import verify_index
from chunk_legge import REGISTRY, SOURCE, SOURCE_ID, assemble, artifacts, without_pages
from chunk_zhouyi import ROOT, dump, load


MANIFEST = "docs/chunking/legge-independent.json"
COMPARISON = "docs/chunking/legge-reconciliation.json"
STRUCTURAL = {"jing", "tuan", "da-xiang", "xiao-xiang", "wenyan"}


def independent_layer(record):
    layer = record["layer"]
    if layer == "xi-ci":
        return "xici-shang" if record["source_section"] == "III.1" else "xici-xia"
    return {"xu-gua": "xugua", "za-gua": "zagua"}.get(layer, layer)


def compare(register, independent):
    primary = defaultdict(set)
    blind = defaultdict(set)
    actual_notes = {}
    independent_notes = {}
    for row in register.rows:
        if row["status"] != "included":
            continue
        record = register.entries[row["chunk_ids"][0]][0]
        if record["layer"] == "translator-note":
            anchor, *continuations = [loc["anchor"] for loc in record["locator"]]
            actual_notes[anchor] = [record["key"], sorted(record.get("related_keys", ())), continuations]
            continue
        for start, end in row["offsets"]:
            for line in range(register.line(start), register.line(end - 1) + 1):
                primary[record["layer"], line].update([record["key"], *record.get("related_keys", ())])
    for record in independent["records"]:
        layer = independent_layer(record)
        if layer == "translator-note":
            independent_notes[record["anchor"]] = [record["key"], sorted(record.get("related_keys", ())),
                                                   record.get("continued_anchors", [])]
            continue
        for span in record["spans"]:
            first, last = span["lines_1based_inclusive"]
            for line in range(first, last + 1):
                blind[layer, line].update([record["key"], *record.get("related_keys", ())])
    result = {
        "matches_by_layer": dict(sorted(Counter(layer for layer, line in primary.keys() & blind.keys()
                                                if primary[layer, line] == blind[layer, line]).items())),
        "differences_by_line_and_layer": [
            {"layer": layer, "line": line, "final_keys": sorted(primary[layer, line]),
             "independent_keys": sorted(blind[layer, line])}
            for layer, line in sorted(primary.keys() | blind.keys()) if primary[layer, line] != blind[layer, line]
        ],
        "matching_note_anchors": sum(actual_notes[a] == independent_notes[a]
                                     for a in actual_notes.keys() & independent_notes.keys()),
        "note_differences": [
            {"anchor": a, "final": actual_notes.get(a), "independent": independent_notes.get(a)}
            for a in sorted(actual_notes.keys() | independent_notes.keys())
            if actual_notes.get(a) != independent_notes.get(a)
        ],
    }
    return result


def verify_decisions(register, journal):
    rows = {r["case_id"]: r for r in register.rows if "case_id" in r}
    cases = {case["case_id"]: case for case in journal["cases"] if case["source_id"] == SOURCE_ID}
    assert rows.keys() == cases.keys()
    for identity, case in cases.items():
        decision = case["decision"]
        row = rows[identity]
        assert row["status"] == {"approved": "included"}.get(decision["status"], decision["status"])
        assert row["locator"] == case["locator"]
        if decision["status"] != "approved":
            assert "chunk_ids" not in row
    for status, selected, expected in (("approved", "paired", "included"), ("excluded", "reference", "excluded")):
        fixture = deepcopy(journal)
        example = next(c for c in fixture["cases"] if c["case_id"] == "legge-appendix-iii-5575-robes")
        example["decision"] = {"status": status, "selected_option": selected, "date": "2026-12-12",
                               "author": "Regression fixture", "reason": "Synthetic approved review"}
        approved = deepcopy(fixture)
        for _ in range(2):
            rebuilt = assemble(load("knowledge/index.json"), fixture)
            assert fixture == approved
            row = next(r for r in rebuilt.rows if r.get("case_id") == example["case_id"])
            assert row["status"] == expected
            if status == "approved":
                record, _ = rebuilt.entries[row["chunk_ids"][0]]
                assert record["key"] == "01:hexagram" and record["related_keys"] == ["02:hexagram"]


def verify_structural_boundaries(register, independent):
    def characters(spans):
        return {offset for start, end in spans for offset in range(start, end)
                if not register.source[offset].isspace()}

    primary = {}
    for row in register.rows:
        if row["status"] == "included":
            record = register.entries[row["chunk_ids"][0]][0]
            if record["layer"] in STRUCTURAL:
                primary[record["layer"], record["key"]] = characters(row["offsets"])
    blind = {
        (record["layer"], record["key"]): characters(
            [span["offsets_codepoint_0based_half_open"] for span in record["spans"]])
        for record in independent["records"] if record["layer"] in STRUCTURAL
    }
    assert len(primary) == len(blind) == 979
    assert primary == blind


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-reconciliation", action="store_true")
    args = parser.parse_args()
    index = load("knowledge/index.json")
    journal = load("docs/chunking_review.json")
    register = assemble(index, journal)
    for file, value in artifacts(register).items():
        assert (ROOT / file).read_text(encoding="utf-8") == value, file
    registry = load(REGISTRY)
    rows = registry["fragments"]
    assert len(registry["sections"]) == 82
    intervals = sorted((a, b) for r in rows for a, b in r["offsets"])
    assert intervals[0][0] == 0 and intervals[-1][1] == len(register.source)
    assert all(a < b and b == c for (a, b), (c, _) in zip(intervals, intervals[1:]))
    assert len({r["fragment_id"] for r in rows}) == len(rows)
    assert Counter(chunk for r in rows for chunk in r.get("chunk_ids", ())) == Counter(register.entries.keys())
    targets = [r for r, _ in register.entries.values()]
    only_legge = dict(index, records=targets, source_files={SOURCE: index["source_files"][SOURCE]})
    verify_index(only_legge, "knowledge", {})
    assert {r["hexagram"] for r in targets} == set(range(1, 65))
    assert Counter(r["kind"] for r in targets if r["layer"] == "jing") == {
        "judgment": 64, "line": 384, "special": 2,
    }
    assert Counter(r["layer"] for r in targets if r["layer"] in STRUCTURAL) == {
        "jing": 450, "tuan": 64, "da-xiang": 64, "xiao-xiang": 386, "wenyan": 15,
    }
    checks = {"p007-n8-1": "01:judgment", "p007-n8-2": "01:hexagram",
              "p007-n8-3": "01:line:6", "p007-n8-4": "01:special:yong9"}
    for record in targets:
        loc = record["locator"][0]
        if loc.get("anchor") in checks:
            assert record["key"] == checks.pop(loc["anchor"]) and loc["section"].startswith("II.")
    assert not checks
    assert without_pages("gentle[364]man and the [70] king [= the first]") == "gentleman and the king [= the first]"
    assert all("<li " not in body and "<sup>" not in body for _, body in register.entries.values())
    verify_decisions(register, journal)
    independent = load(MANIFEST)
    assert independent["source_sha256"] == register.digest
    assert independent["source_sha256_lf"] == sha256(register.source.encode("utf-8")).hexdigest()
    assert [r["symbol"] for r in independent["hexagrams"]] == [r["symbol"] for r in index["hexagrams"]]
    verify_structural_boundaries(register, independent)
    comparison = compare(register, independent)
    assert not [d for d in comparison["differences_by_line_and_layer"] if d["layer"] in STRUCTURAL]
    path = ROOT / COMPARISON
    if args.write_reconciliation:
        path.write_text(dump(comparison), encoding="utf-8", newline="\n")
    else:
        assert path.read_text(encoding="utf-8") == dump(comparison)
    print(f'{len(targets)} chunks; {len(intervals)} continuous intervals; '
          f'{len(comparison["differences_by_line_and_layer"])} supplementary comparison rows; '
          f'{len(comparison["note_differences"])} differing note anchors.')


if __name__ == "__main__":
    main()
