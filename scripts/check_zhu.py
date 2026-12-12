"""Verify the Zhu Xi corpus and compare it with the independent annotation."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256

from chunk_zhouyi import ROOT, dump, encode_source_url, load
from chunk_zhu import CANON, REGISTRY, REVIEWS, SOURCE_ID, SOURCE_SHA, artifacts, assemble


MANIFEST = "docs/chunking/zhu-independent.json"
COMPARISON = "docs/chunking/zhu-reconciliation.json"


def assignment_diff(register, independent):
    final = {}
    blind = {}
    layers = {record["layer"] for record in independent["records"]}
    normalized = {"xi-ci": "xici", "xu-gua": "xugua", "za-gua": "zagua"}

    def assign(target, spans, label):
        for a, b in spans:
            for offset in range(a, b):
                if not register.source[offset].isspace() and register.source[offset] not in "〈〉":
                    target[offset] = label

    for row in register.rows:
        if row["status"] != "included":
            continue
        record = register.entries[row["chunk_ids"][0]][0]
        layer = record["layer"]
        if layer.startswith("xici-") and "xi-ci" in layers:
            layer = "xici"
        if layer in layers or layer in {normalized.get(x) for x in layers}:
            assign(final, row["offsets"], (layer, record["key"], record.get("author", "朱熹")))
    for record in independent["records"]:
        spans = [s["offsets_codepoint_0based_half_open"] for s in record["spans"]]
        assign(blind, spans, (normalized.get(record["layer"], record["layer"]), record["key"],
                              record.get("author") or CANON))
    differences = defaultdict(list)
    matched = Counter()
    for offset in sorted(final.keys() | blind.keys()):
        ours, theirs = final.get(offset), blind.get(offset)
        if ours == theirs:
            matched[ours[0]] += 1
        else:
            differences[register.line(offset), ours, theirs].append(register.source[offset])
    return {
        "matched_characters_by_layer": dict(matched),
        "differences_by_line_and_key": [
            {"line": line, "final_assignment": ours, "independent_assignment": theirs, "comparison_text": "".join(chars)}
            for (line, ours, theirs), chars in differences.items()
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-reconciliation", action="store_true")
    args = parser.parse_args()
    index = load("knowledge/index.json")
    journal = load(REVIEWS)
    register, bounds = assemble(index, journal)
    for file, data in artifacts(register, bounds, index).items():
        assert (ROOT / file).read_text(encoding="utf-8") == data, file
    registry = load(REGISTRY)
    rows = registry["fragments"]
    intervals = sorted((a, b) for r in rows for a, b in r["offsets"])
    assert intervals[0][0] == 0 and intervals[-1][1] == len(register.source)
    assert all(b == c for (_, b), (c, _) in zip(intervals, intervals[1:]))
    assert len({r["fragment_id"] for r in rows}) == len(rows)
    cases = {case["case_id"]: case for case in journal["cases"] if case["source_id"] == SOURCE_ID}
    assert set(cases) == {row["case_id"] for row in rows if "case_id" in row}
    assert all(row["status"] == cases[row["case_id"]]["decision"]["status"]
               for row in rows if "case_id" in row)
    assert cases["zhu-xi-xici-shang-1909-qian-kun"]["decision"]["status"] == "excluded"
    corrections = {item["id"]: item for item in register.corrections}
    assert Counter(identity for row in rows for identity in row.get("correction_ids", ())) == Counter(corrections.keys())
    for row in rows:
        for identity in row.get("correction_ids", ()):
            item = corrections[identity]
            record, body = register.entries[row["chunk_ids"][0]]
            assert item["replacement"] in body and item["original"] not in body, identity
            assert any(encode_source_url(item["facsimile_url"]) in loc["source_urls"]
                       for loc in record["locator"]), identity
    lemmata = [r for r, _ in register.entries.values() if r.get("author") == CANON]
    assert Counter(r["kind"] for r in lemmata if r["layer"] == "jing") == {
        "judgment": 64, "line": 384, "special": 2,
    }
    assert Counter(r["layer"] for r in lemmata)["xiao-xiang"] == 385
    assert "zhu-xi:xiao-xiang:10:line:6:lemma" not in register.entries
    independent = load(MANIFEST)
    assert independent["source_sha256"] == SOURCE_SHA
    assert independent["pages_sha256"] == sha256((ROOT / "sources/zhu-xi/pages.json").read_bytes()).hexdigest()
    for figure, review in zip(register.figures, independent["hexagrams"], strict=True):
        assert (figure["number"], figure["symbol"]) == (review["hexagram"], review["symbol"])
    compared = assignment_diff(register, independent)
    if "xi-ci" in {r["layer"] for r in independent["records"]}:
        assert {r["line"] for r in compared["differences_by_line_and_key"]} == {2188, 2189, 2363}
    for (number, position), reading in {
        (23, 5): "六四貫魚", (57, 3): "九二頻巽", (61, 2): "九三鳴鶴",
    }.items():
        assert register.entries[f"zhu-xi:jing:{number:02}:line:{position}:lemma"][1].startswith(reading)
    assert "九二也" in register.entries["zhu-xi:wenyan:01:line:2"][1]
    assert "及時而進也" in register.entries["zhu-xi:wenyan:01:line:4"][1]
    assert "取象如此" in register.entries["zhu-xi:da-xiang:22:hexagram"][1]
    assert register.entries["zhu-xi:jing:05:line:1:lemma"][1] == "初九需于郊利用恒"
    path = ROOT / COMPARISON
    if args.write_reconciliation:
        path.write_text(dump(compared), encoding="utf-8", newline="\n")
    else:
        assert path.read_text(encoding="utf-8") == dump(compared)
    print(f"{len(register.entries)} saved chunks; {len(intervals)} continuous intervals; "
          f'{len(compared["differences_by_line_and_key"])} comparison rows.')


if __name__ == "__main__":
    main()
