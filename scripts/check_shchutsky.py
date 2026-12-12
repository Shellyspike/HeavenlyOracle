"""Verify the private Shchutsky corpus and compare it with the blind annotation."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
import re

from check_zhouyi import verify_index, verify_source_uris
from chunk_shchutsky import DECISIONS, INDEX, JOURNAL, PRIVATE, ROOT, assemble, artifacts
from chunk_zhouyi import dump, load


INDEPENDENT = f"{PRIVATE}/review/independent/manifest.json"
COMPARISON = f"{PRIVATE}/review/shchutsky-reconciliation.json"


def compare(register, independent):
    observed = {}
    annotations = defaultdict(list)
    for record, _ in register.entries.values():
        loc = record["locator"][0]
        if record["layer"] != "edition-note":
            observed[record["layer"], record["key"]] = loc["ranges"]
        else:
            number = int(loc["anchor"].removeprefix("refer-s"))
            annotations[number].append(dict(key=record["key"], ranges=loc["ranges"],
                                            author=record.get("author", "Ю. К. Щуцкий"),
                                            related_keys=record.get("related_keys", [])))
    expected = {(r["layer"], r["key"]): r["ranges"] for r in independent["records"]}
    assert len(observed) == len(expected) == 964 and observed == expected
    differences = []
    matched = 0
    assert set(map(str, (n["number"] for n in independent["notes"]))) == register.decisions["notes"].keys()
    for note in independent["notes"]:
        number = note["number"]
        independent_parts = [
            dict(key=note["key"], ranges=part["ranges"], author=part["author"],
                 related_keys=sorted(note["related_keys"]))
            for part in (note["parts"] or [note]) if part["status"] == "included"
        ]
        main_parts = annotations[number]
        if main_parts == independent_parts:
            matched += 1
        else:
            decision = register.decisions["notes"][str(number)]
            differences.append(dict(number=number, primary=main_parts, independent=independent_parts,
                                    disposition=decision))
    return dict(structural_matches=len(expected), identical_note_numbers=matched,
                differences=differences)


def verify_journal(index, decisions, journal, register):
    outcomes = {r["case_id"]: r for r in register.rows if "case_id" in r}
    assert outcomes.keys() == {c["case_id"] for c in journal["cases"]}
    for case in journal["cases"]:
        row = outcomes[case["case_id"]]
        assert row["locator"] == case["locator"]
        assert row["status"] == {"approved": "included"}.get(case["decision"]["status"], case["decision"]["status"])
        if case["decision"]["selected_option"] == "unknown-author":
            record, _ = register.entries[row["chunk_ids"][0]]
            assert record["author"] == "Автор не установлен"
    sample = "shchutsky-refer-s722-author"
    for status, option, expected in (
        ("approved", "unknown-author", "included"),
        ("approved", "translator", "included"),
        ("excluded", "other-author", "excluded"),
    ):
        fixture = deepcopy(journal)
        case = next(c for c in fixture["cases"] if c["case_id"] == sample)
        case["decision"] = dict(status=status, selected_option=option, reason="Regression fixture",
                                author="Test", date="2026-12-12", fragment_author="Ю. К. Щуцкий")
        original = deepcopy(fixture)
        for _ in range(2):
            rebuilt = assemble(index, decisions, fixture)
            row = next(r for r in rebuilt.rows if r.get("case_id") == sample)
            assert row["status"] == expected and fixture == original
            if expected == "included":
                record, _ = rebuilt.entries[row["chunk_ids"][0]]
                assert record["key"] == "01:line:2"
                if option == "unknown-author":
                    assert record["author"] == "Автор не установлен"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-reconciliation", action="store_true")
    args = parser.parse_args()
    public = load("knowledge/index.json")
    private, decisions, journal = load(INDEX), load(DECISIONS), load(JOURNAL)
    register = assemble(private, decisions, journal)
    assert public["hexagrams"] == private["hexagrams"]
    verify_source_uris()
    own_ids = verify_index(private, PRIVATE, {})
    assert own_ids.isdisjoint(r["id"] for r in public["records"])
    for path in (ROOT / "knowledge").rglob("*"):
        if path.suffix in {".json", ".md"}:
            contents = path.read_text(encoding="utf-8")
            assert all(term not in contents for term in ("sources_private/", "knowledge_private/", "shchutsky-1993"))
    for path, text in artifacts(register).items():
        assert (ROOT / path).read_text(encoding="utf-8") == text, path
    ranges = sorted(row["locator"][0]["ranges"][0] for row in register.rows)
    assert ranges[0][0] == 1 and ranges[-1][-1] == len(register.lines)
    assert all(a <= b and b + 1 == c for (a, b), (c, _) in zip(ranges, ranges[1:]))
    assert len({r["fragment_id"] for r in register.rows}) == len(ranges)
    assert Counter(chunk for r in register.rows for chunk in r.get("chunk_ids", ())) == Counter(own_ids)
    assert {record["hexagram"] for record in private["records"]} == set(range(1, 65))
    for record, body in register.entries.values():
        if record["layer"] == "edition-note":
            assert record.get("author", "Ю. К. Щуцкий") in {
                "Ю. К. Щуцкий", "А. И. Кобзев", "Н. И. Конрад", "Автор не установлен",
            }
        else:
            assert "---" not in body.splitlines() and "[**<<<**]" not in body
        for img in re.findall(r'src="([^"]+)"', body):
            assert (ROOT / PRIVATE / Path(record["file"]).parent / img).resolve().is_file(), img
    verify_journal(private, decisions, journal, register)
    manifest = load(INDEPENDENT)
    assert manifest["source_sha256"] == register.digest
    comparison = compare(register, manifest)
    out = ROOT / COMPARISON
    if args.write_reconciliation:
        out.write_text(dump(comparison), encoding="utf-8", newline="\n")
    else:
        assert out.read_text(encoding="utf-8") == dump(comparison)
    print(len(own_ids), "private chunks.", dict(Counter(r["status"] for r in register.rows)))


if __name__ == "__main__":
    main()
