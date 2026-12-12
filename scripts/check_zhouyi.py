"""Verify the intermediate Zhouyi delivery without changing the workspace."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import re
import subprocess
from urllib.parse import unquote

from chunk_zhouyi import (ROOT, SOURCE, SOURCE_SHA, artifacts, assemble, encode_source_url,
                          load, target, validate_journal, validate_source_url)


def verify_source_uris():
    original = "https://zh.wikisource.org/wiki/周易?oldid=123#卷一"
    encoded = encode_source_url(original)
    validate_source_url(encoded)
    assert unquote(encoded) == original
    assert encode_source_url(encoded) == encoded
    for bad in (original, "https://example.org/a b", "https://example.org/%G0", "https:///path"):
        try:
            validate_source_url(bad)
        except ValueError:
            continue
        raise AssertionError(f"Invalid source URI accepted: {bad}")


def verify_journals(corpus, public, private, journal, private_journal):
    for index, document in ((public, journal), (private, private_journal)):
        validate_journal(document, index["access"])
        for case in document["cases"]:
            assert case["source_id"] in index["sources"], case["case_id"]
            for loc in case["locator"]:
                for url in loc["source_urls"]:
                    validate_source_url(url)
                assert loc["path"] in index["source_files"], case["case_id"]
                length = len((ROOT / loc["path"]).read_text(encoding="utf-8").splitlines())
                assert all(end <= length for _, end in loc["ranges"]), case["case_id"]
    rows = {r["case_id"]: r for r in corpus.rows if "case_id" in r}
    for case in journal["cases"]:
        status = case["decision"]["status"]
        if case["source_id"] == "zhouyi":
            assert rows[case["case_id"]]["status"] == {"approved": "included"}.get(status, status)
        if status == "excluded" and "former_chunk_id" in case:
            assert case["former_chunk_id"] not in {record["id"] for record in public["records"]}
    assert corpus.cases == [case for case in journal["cases"] if case["source_id"] == "zhouyi"]

    identity = "zhouyi-xiao-xiang-2917-0"
    for decision_status, outcome in (("approved", "included"), ("excluded", "excluded")):
        fixture = deepcopy(journal)
        example = next(case for case in fixture["cases"] if case["case_id"] == identity)
        example["decision"] = {"status": decision_status, "reason": "Synthetic regression check",
                               "author": "Test", "date": "2026-12-12",
                               "selected_option": "variant" if decision_status == "approved" else "unconfirmed"}
        rebuilt = assemble(fixture)
        assert next(case for case in rebuilt.cases if case["case_id"] == identity) == example
        assert next(row for row in rebuilt.rows if row.get("case_id") == identity)["status"] == outcome
        assert ("zhouyi:xiao-xiang:42:line:5:standalone" in rebuilt.entries) == (decision_status == "approved")

    malformed = deepcopy(journal)
    malformed["cases"][0]["locator"] = malformed["cases"][0]["locator"][0]
    changed = deepcopy(journal)
    next(case for case in changed["cases"] if case["case_id"] == "zhouyi-xiao-xiang-2977-0")["original_text"] += "!"
    for invalid in (malformed, changed):
        try:
            assemble(invalid)
        except ValueError:
            continue
        raise AssertionError("Invalid journal accepted")


def verify_index(index, directory, chunk_files):
    seen = set()
    sources = {}
    for relative, expected in index["source_files"].items():
        path = ROOT / relative
        data = path.read_bytes()
        assert sha256(data).hexdigest() == expected, relative
        sources[relative] = len(data.decode("utf-8").splitlines())
    valid_keys = {record["key"] for record in index["records"]}
    if directory == "knowledge_private":
        valid_keys |= {record["key"] for record in load("knowledge/index.json")["records"]}
    for record in index["records"]:
        identity = record["id"]
        assert identity not in seen, identity
        seen.add(identity)
        assert record["source_id"] in index["sources"], identity
        key, kind = record["key"], record["kind"]
        if kind == "special":
            assert record["hexagram"] in (1, 2), identity
            assert "line" not in record and record["special"] == {1: "yong9", 2: "yong6"}[record["hexagram"]]
            position = 7
        else:
            assert "special" not in record, identity
            position = record["line"] if kind == "line" else 0
            assert ("line" in record) == (kind == "line"), identity
        assert key == target(record["hexagram"], position, kind)[0], identity
        assert (record.get("scope") == "book") == (kind == "book-note"), identity
        related = record.get("related_keys", [])
        assert key not in related and set(related) <= valid_keys, (identity, related)
        path = (ROOT / directory / record["file"]).resolve()
        assert path.is_relative_to(ROOT / directory), (identity, path)
        assert path.parent.name == f'{record["hexagram"]:02}', identity
        if path not in chunk_files:
            chunk_files[path] = path.read_text(encoding="utf-8")
        assert chunk_files[path].count(f'<a id="{record["anchor"]}"></a>') == 1, identity
        for locator in record["locator"]:
            assert locator["path"] in sources, identity
            for url in locator["source_urls"]:
                validate_source_url(url)
            for start, end in locator["ranges"]:
                assert 1 <= start <= end <= sources[locator["path"]], identity
    return seen


def main():
    verify_source_uris()
    corpus = assemble()
    public = load("knowledge/index.json")
    private = load("knowledge_private/index.json")
    journal = load("docs/chunking_review.json")
    files = {}
    assert public["hexagrams"] == private["hexagrams"] == corpus.figures
    assert public["access"] == "public" and private["access"] == "private"
    assert not (verify_index(public, "knowledge", files) &
                verify_index(private, "knowledge_private", files))
    for record, body in corpus.entries.values():
        path = ROOT / "knowledge" / record["file"]
        section = files[path].split(f'<a id="{record["anchor"]}"></a>', 1)[1]
        section = section.split('<a id="', 1)[0].strip()
        assert section.split("\n\n", 1)[1] == body, record["id"]
    core = [r for r, _ in corpus.entries.values() if r["layer"] == "jing"]
    assert Counter(r["kind"] for r in core) == {"judgment": 64, "line": 384, "special": 2}
    expected_core = {target(number, position)[0]
                     for number in range(1, 65) for position in range(7 + (number in (1, 2)))}
    assert {r["key"] for r in core} == expected_core
    positions = "初二三四五上"
    for r in core:
        if r["kind"] != "line":
            continue
        marker = corpus.entries[r["id"]][1][:2]
        position = r["line"]
        bit = corpus.figures[r["hexagram"] - 1]["lines_bottom_up"][position - 1]
        polarity = "九" if bit else "六"
        ordinal = positions[position - 1]
        assert marker == (ordinal + polarity if position in (1, 6) else polarity + ordinal), (r["id"], marker)
    review = load("docs/chunking/zhouyi-independent.json")
    assert review["source_sha256"] == SOURCE_SHA
    assert review["pages_sha256"] == sha256((ROOT / "sources/zhou-yi/pages.json").read_bytes()).hexdigest()
    assert len(review["hexagrams"]) == 64
    for independent, figure in zip(review["hexagrams"], corpus.figures):
        assert independent["hexagram"] == figure["number"]
        assert independent["symbol"] == figure["symbol"]
        assert independent["lower"] == figure["lower_trigram"]["name_zh"]
        assert independent["upper"] == figure["upper_trigram"]["name_zh"]
    approved_ids = {identity for row in corpus.rows if row.get("case_id") and row["status"] == "included"
                    for identity in row["chunk_ids"]}
    baseline = [r for r, _ in corpus.entries.values() if r["id"] not in approved_ids]
    independent_keys = Counter((r["key"], r["layer"].replace("xu-gua", "xugua").replace("za-gua", "zagua"))
                               for r in review["records"] if r["layer"] != "xi-ci")
    assert independent_keys == Counter((r["key"], r["layer"]) for r in baseline
                                       if not r["layer"].startswith("xici-"))
    assert Counter(r["key"] for r in review["records"] if r["layer"] == "xi-ci") == Counter(
        r["key"] for r in baseline if r["layer"].startswith("xici-"))
    assert sum("author" in r for r in baseline) == sum(
        bool(r.get("author")) for r in review["records"]
    )
    for r, _ in corpus.entries.values():
        if r["layer"] in ("xici-shang", "xici-xia", "xugua", "zagua"):
            assert r["author"] == "Конфуций 孔子 (традиционная атрибуция в Wikisource)"
    assert corpus.entries["zhouyi:jing:10:judgment"][1].startswith("履虎尾")
    assert corpus.entries["zhouyi:jing:12:judgment"][1].startswith("否之匪人")
    assert corpus.entries["zhouyi:jing:13:judgment"][1].startswith("同人于野")
    assert corpus.entries["zhouyi:jing:29:judgment"][1].startswith("習坎：")
    assert corpus.entries["zhouyi:xiao-xiang:49:line:2"][1].startswith("已日革之")
    assert "巳日革之" in corpus.entries["zhouyi:xiao-xiang:49:line:2:standalone"][1]
    assert corpus.entries["zhouyi:xici-xia:01:hexagram:l3364"][0]["related_keys"] == ["02:hexagram"]
    assert "zhouyi:xici-xia:14:line:6:l3364" in corpus.entries
    assert corpus.entries["zhouyi:xici-xia:43:hexagram:l3372"][1].endswith("蓋取諸夬。")
    verify_journals(corpus, public, private, journal, load("knowledge_private/chunking_review.json"))
    assert len({row["fragment_id"] for row in corpus.rows}) == len(corpus.rows)
    assert Counter(identity for row in corpus.rows for identity in row.get("chunk_ids", ())) == Counter(corpus.entries.keys())
    assert {row["case_id"] for row in corpus.rows if row["status"] == "pending"} == {
        case["case_id"] for case in journal["cases"] if case["source_id"] == "zhouyi"
        and case["decision"]["status"] == "pending"
    }
    for page in corpus.pages:
        assert (ROOT / "sources/zhou-yi/html" / page["file"]).is_file(), page["file"]
    for path, expected in artifacts(corpus, public, private, journal).items():
        assert (ROOT / path).read_text(encoding="utf-8") == expected, path
    marker = re.compile(r"sources_private/|knowledge_private/|shchutsky-1993")
    for path in [*files.keys(), ROOT / "knowledge/index.json", *ROOT.glob("docs/chunking/zhouyi-*.json")]:
        if path.is_relative_to(ROOT / "knowledge_private"):
            continue
        assert not marker.search(path.read_text(encoding="utf-8")), path
    for args in (
        ["ls-files", "--", "sources_private", "knowledge_private", "results"],
        ["log", "--all", "--format=%H", "--", "sources_private", "knowledge_private", "results"],
    ):
        assert not subprocess.check_output(["git", *args], cwd=ROOT, text=True)
    subprocess.run(["git", "check-ignore", "sources_private", "knowledge_private", "results"],
                   cwd=ROOT, check=True, capture_output=True)
    print("Zhouyi: source coverage, exact selected text, 64 figures, 384 line signs, two indexes, "
          "independent keys, hashes, anchors, pending cases and Git separation verified.")


if __name__ == "__main__":
    main()
