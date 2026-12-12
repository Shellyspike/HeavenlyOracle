"""Verify the second source and compare it with the blind annotation."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256

from chunk_wang import AUTHOR, CORRECTIONS_FILE, REGISTRY, REVIEW, ROOT, SOURCE_SHA, artifacts, assemble, dump, load


MANIFEST = "docs/chunking/wang-independent.json"
APPENDICES_MANIFEST = "docs/chunking/wang-appendices-independent.json"
COMPARISON = "docs/chunking/wang-reconciliation.json"
CANON = "Древнекитайский канон (текст в редакции 四部叢刊本)"


def compare(register, independent):
    final = {}
    for row in register.rows:
        if "chunk_ids" in row:
            record = register.entries[row["chunk_ids"][0]][0]
            if record["layer"] in {"xugua", "zagua"}:
                continue
            for a, b in row["offsets"]:
                for offset in range(a, b):
                    final[offset] = (record["layer"], record["key"], record.get("author", "Ван Би"))
    blind = {}
    for record in independent["records"]:
        author = {None: CANON, "王弼": "Ван Би", "韓康伯": AUTHOR}[record.get("author")]
        for span in record["spans"]:
            a, b = [register.starts[line - 1] + column - 1 for line, column in (span["from"], span["until"])]
            layer = record["layer"]
            if layer == "xi-ci":
                layer = "xici-shang" if span["from"][0] < 3707 else "xici-xia"
            for offset in range(a, b):
                blind[offset] = (layer, record["key"], author)
    differences = defaultdict(list)
    matches = Counter()
    for offset in sorted(final.keys() | blind.keys()):
        if register.source[offset].isspace() or register.source[offset] in "〈〉":
            continue
        ours, theirs = final.get(offset), blind.get(offset)
        if ours == theirs:
            matches[ours[2]] += 1
        else:
            differences[register.line(offset), ours, theirs].append(register.source[offset])
    return {
        "matched_characters_by_attribution": dict(matches),
        "differences_by_line_and_key": [
            {"line": line, "final_assignment": ours, "independent_assignment": theirs, "comparison_text": "".join(chars)}
            for (line, ours, theirs), chars in differences.items()
        ],
    }


def compare_appendices(register, independent):
    final = {}
    blind = {}
    for row in register.rows:
        if row["status"] != "included":
            continue
        record = register.entries[row["chunk_ids"][0]][0]
        if record["layer"] in {"xugua", "zagua"}:
            for a, b in row["offsets"]:
                for offset in range(a, b):
                    final[offset] = (record["layer"], record["key"], record["author"])
    for record in independent["records"]:
        layer = record["layer"].replace("-", "")
        author = AUTHOR if record["author"] else CANON
        for span in record["spans"]:
            a, b = span["offsets_codepoint_0based_half_open"]
            for offset in range(a, b):
                blind[offset] = (layer, record["key"], author)
    differences = defaultdict(list)
    for offset in sorted(final.keys() | blind.keys()):
        if not register.source[offset].isspace() and register.source[offset] not in "〈〉" and final.get(offset) != blind.get(offset):
            differences[register.line(offset), final.get(offset), blind.get(offset)].append(register.source[offset])
    return [{"line": line, "final_assignment": ours, "independent_assignment": theirs,
             "comparison_text": "".join(chars)} for (line, ours, theirs), chars in differences.items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-reconciliation", action="store_true")
    args = parser.parse_args()
    index = load("knowledge/index.json")
    journal = load(REVIEW)
    register = assemble(index, journal)
    expected = artifacts(register, index)
    for path, data in expected.items():
        assert (ROOT / path).read_text(encoding="utf-8") == data, path
    registry = load(REGISTRY)
    correction_ids = [identity for row in registry["fragments"] for identity in row.get("correction_ids", ())]
    assert Counter(correction_ids) == Counter(item["id"] for item in load(CORRECTIONS_FILE)["replacements"])
    assert register.entries["wang-bi:jing:61:line:5:lemma"][1].startswith("九五有孚攣如")
    assert register.entries["wang-bi:tuan:62:judgment:lemma"][1].startswith("象曰小過")
    assert any(r["id"] == "han-kangbo:xici-xia:17:hexagram:l3783" for r, _ in register.entries.values())
    supplement = [r for r in index["records"] if r["source_id"] == "han-kangbo-siku"]
    assert len(supplement) == 1 and supplement[0]["key"] == "59:hexagram" and supplement[0]["author"] == AUTHOR
    coverage = sorted((a, b) for row in registry["fragments"] for a, b in row["offsets"])
    assert coverage[0][0] == 0 and coverage[-1][-1] == len(register.source)
    assert all(right == following for (_, right), (following, _) in zip(coverage, coverage[1:]))
    assert len({row["fragment_id"] for row in registry["fragments"]}) == len(registry["fragments"])
    cases = {case["case_id"]: case for case in journal["cases"]}
    for row in registry["fragments"]:
        if "case_id" in row:
            decision = cases[row["case_id"]]["decision"]["status"]
            assert row["status"] == {"approved": "included"}.get(decision, decision)
    assert cases["wang-bi-xici-xia-3779-boat"]["decision"]["status"] == "excluded"
    assert {row["case_id"] for row in registry["fragments"] if row["status"] == "pending"} == {
        case["case_id"] for case in journal["cases"] if case["source_id"] == "wang-bi"
        and case["decision"]["status"] == "pending"
    }
    test_journal = deepcopy(journal)
    next(c for c in test_journal["cases"] if c["case_id"] == "wang-bi-xici-xia-3779-boat")["original_text"] += "!"
    try:
        assemble(index, test_journal)
    except ValueError as error:
        assert "Source evidence changed" in str(error)
    else:
        raise AssertionError("A changed source witness was accepted")
    lemmata = [r for r, _ in register.entries.values() if r.get("author") == CANON]
    assert Counter(r["kind"] for r in lemmata if r["layer"] == "jing") == {
        "judgment": 64, "line": 384, "special": 2,
    }
    positions = "初二三四五上"
    for record in lemmata:
        if record["layer"] != "jing" or record["kind"] != "line":
            continue
        n, position = record["hexagram"], record["line"]
        bit = index["hexagrams"][n - 1]["lines_bottom_up"][position - 1]
        polarity = "九" if bit else "六"
        ordinal = positions[position - 1]
        marker = ordinal + polarity if position in (1, 6) else polarity + ordinal
        body = register.entries[record["id"]][1].replace("𥘉", "初")
        assert body.startswith(marker), record["id"]
    independent = load(MANIFEST)
    assert independent["source_sha256"] == SOURCE_SHA
    assert independent["pages_sha256"] == sha256((ROOT / "sources/wang-bi-han-kangbo/pages.json").read_bytes()).hexdigest()
    for figure, review in zip(index["hexagrams"], independent["hexagrams"], strict=True):
        assert (figure["number"], figure["symbol"]) == (review["hexagram"], review["symbol"])
        assert figure["lower_trigram"]["name_zh"] == review["lower"].replace("兊", "兌")
        assert figure["upper_trigram"]["name_zh"] == review["upper"].replace("兊", "兌")
    compared = compare(register, independent)
    for row in compared["differences_by_line_and_key"]:
        actual = row["final_assignment"]
        reviewed = row["independent_assignment"]
        if actual is None and row["line"] == 3125:
            assert reviewed == ("tuan", "62:judgment", "Ван Би"), row
        elif reviewed is None:
            assert row["comparison_text"] in {"象曰", "彖曰", "文言曰", "文", "言曰", "曰", "象", "彖"}, row
        else:
            assert actual == ("wenyan", "01:hexagram", "Ван Би"), row
            assert reviewed[0] == "wenyan" and reviewed[2] == "Ван Би", row
            assert reviewed[1] in {"01:judgment", "01:special:yong9"}, row
            assert any(r["key"] == actual[1] and reviewed[1] in r.get("related_keys", ())
                       and any(a <= row["line"] <= b for loc in r["locator"] for a, b in loc["ranges"])
                       for r, _ in register.entries.values()), row
    appendix_source = load(APPENDICES_MANIFEST)
    assert appendix_source["source_sha256"] == SOURCE_SHA
    compared["appendices_differences_by_line_and_key"] = compare_appendices(register, appendix_source)
    path = ROOT / COMPARISON
    if args.write_reconciliation:
        path.write_text(dump(compared), encoding="utf-8", newline="\n")
    else:
        assert path.read_text(encoding="utf-8") == dump(compared)
    print(f'{len(register.entries)} saved chunks; {len(coverage)} continuous intervals; '
          f'{len(compared["differences_by_line_and_key"])} comparison rows for adjudication.')


if __name__ == "__main__":
    main()
