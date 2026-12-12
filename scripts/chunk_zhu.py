"""Build the corpus of the twelve-volume Yuanben Zhouyi Benyi."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import re

from chunk_wang import FIGURE, NOTE, Register, plain, replace_source_records
from chunk_zhouyi import ROOT, dump, encode_source_url, load, validate_journal


SOURCE = "sources/zhu-xi/text.md"
SOURCE_SHA = "d077e58cf912f2dc03c029321e833a4a116dad080db00218c7004a55f8e32dea"
SOURCE_ID = "zhu-xi"
CANON = "Древнекитайский канон (текст в редакции 原本周易本義)"
REVIEWS = "docs/chunking_review.json"
DECISIONS = "scripts/zhu_decisions.json"
CORRECTIONS = "docs/chunking/zhu-corrections.json"
REGISTRY = "docs/chunking/zhu-processing.json"
VOLUMES = [f"卷{i:02}" for i in range(1, 13)]


class ZhuRegister(Register):
    def __init__(self, source, pages, figures, relocations):
        super().__init__(source, pages, figures, source_path=SOURCE, source_id=SOURCE_ID, canonical_author=CANON)
        self.relocations = relocations
        self.relocated = {}
        self.reordered_notes = {}
        for item in relocations:
            a, b = item["note"]
            x, y = item["character"]
            if source[a:b] != item["original_note"] or source[x:y] != item["original_character"]:
                raise ValueError(f'Источник изменился: {item["id"]}')
            self.relocated[(x, y)] = item
            if "rendered_note" in item:
                self.reordered_notes[(a, b)] = item["rendered_note"]

    def render(self, span, commentary):
        if commentary and tuple(span) in self.relocated:
            item = self.relocated[tuple(span)]
            return "" if "rendered_note" in item else item["original_character"]
        if commentary and tuple(span) in self.reordered_notes:
            return self.reordered_notes[tuple(span)]
        return super().render(span, commentary)


def section_bounds(register):
    source = register.source
    bounds = {}
    for (a, volume), (b, _) in zip(register.volumes, register.volumes[1:]):
        if volume not in VOLUMES:
            continue
        header = re.search(r"(?m)^周易[^\n]*[經傳] *$", source[a:b])
        end = list(re.finditer(r"(?m)^原本周易本義卷[^\n]*$", source[a:b]))[-1]
        bounds[volume] = (a, a + header.end(), a + end.start(), b)
    assert set(bounds) == set(VOLUMES)
    return bounds


def line_tags(number, figure):
    tags = []
    for i, bit in enumerate(figure["lines_bottom_up"]):
        rank = "初二三四五上"[i]
        polarity = "九" if bit else "六"
        tags.append(rank + polarity if i in (0, 5) else polarity + rank)
    if number in (1, 2):
        tags.append("用九" if number == 1 else "用六")
    for (figure_number, position), reading in {
        (23, 5): "六四貫魚", (57, 3): "九二頻巽", (61, 2): "九三鳴鶴",
    }.items():
        if number == figure_number:
            tags[position - 1] = reading
    return tags


def jing_boundaries(register, begin, end, number):
    source = register.source
    figures = list(FIGURE.finditer(source, begin, end))
    result = []
    for header, next_start in zip(figures, [m.start() for m in figures[1:]] + [end]):
        register.row([(header.start(), header.end())], "structural", "excluded",
                     reason="Знак и подпись триграмм учтены в справочнике.")
        text, offsets = plain(source, header.end(), next_start)
        text = text.replace("𥘉", "初")
        cuts = [(header.end(), number, "jing", 0)]
        cursor = 0
        for i, tag in enumerate(line_tags(number, register.figures[number - 1]), 1):
            cursor = text.index(tag, cursor)
            cuts.append((offsets[cursor], number, "jing", i))
            cursor += len(tag)
        result.extend((a, b, n, layer, position) for (a, n, layer, position), (b, *_)
                      in zip(cuts, cuts[1:] + [(next_start,)]))
        number += 1
    return result


def claim_units(register, units, ignored):
    source = register.source
    lemmata = defaultdict(list)
    notes = defaultdict(list)
    for start, stop, n, layer, position in units:
        cursor = start
        group = (n, layer, position)
        cuts = [(m.start(), m.end(), True) for m in NOTE.finditer(source, start, stop)]
        cuts += [(a, b, False) for a, b in ignored if start <= a < b <= stop]
        for a, b, note in sorted(cuts) + [(stop, stop, False)]:
            assert cursor <= a, (start, a, cursor)
            if source[cursor:a].strip():
                lemmata[group].append((cursor, a))
            if note:
                notes[group].append((a, b))
                notes[group].extend(item["character"] for item in register.relocations if item["note"] == [a, b])
            cursor = b
    for group, spans in lemmata.items():
        register.include(spans, *group, variant="lemma")
    for group, spans in notes.items():
        identity = register.include(spans, *group, commentary=True)
        for item in register.relocations:
            if item["character"] in spans:
                register.rows[-1].setdefault("relocation_ids", []).append(item["id"])
                for loc in register.entries[identity][0]["locator"]:
                    if loc["ranges"][0][0] <= register.line(item["character"][0]) <= loc["ranges"][0][1]:
                        loc["source_urls"].append(encode_source_url(item["facsimile_url"]))


def fill_section(register, start, end, reason):
    spans = sorted((a, b) for r in register.rows for a, b in r["offsets"] if start <= a < end)
    cursor = start
    for a, b in spans + [(end, end)]:
        assert cursor <= a <= b <= end, (register.line(cursor), register.line(a))
        if cursor < a:
            register.row([(cursor, a)], "reference", "excluded", reason=reason)
        cursor = b


def assemble(index, journal):
    validate_journal(journal, "public")
    data = (ROOT / SOURCE).read_bytes()
    if sha256(data).hexdigest() != SOURCE_SHA:
        raise ValueError("Разметка Чжу Си относится к другой редакции исходника.")
    source = data.decode("utf-8").replace("\r\n", "\n")
    decisions = load(DECISIONS)
    register = ZhuRegister(source, load("sources/zhu-xi/pages.json"), index["hexagrams"], decisions.get("relocations", []))
    register.load_corrections(CORRECTIONS, SOURCE_SHA)
    bounds = section_bounds(register)
    cases = {case["case_id"]: case for case in journal["cases"] if case["source_id"] == SOURCE_ID}
    ignored = [item["character"] for item in register.relocations]
    for item in decisions["cases"]:
        spans = item["offsets"]
        case = cases.pop(item["case_id"])
        if case["locator"] != register.locator(spans) or case["original_text"] != source[slice(*spans[0])]:
            raise ValueError(f'Свидетельство изменилось: {case["case_id"]}')
        status = case["decision"]["status"]
        if status == "approved":
            raise ValueError(f'Для включения {case["case_id"]} требуется согласованная разметка фрагмента.')
        if item.get("replaces_text", True):
            ignored.extend(spans)
            register.row(spans, "reference", status, case_id=case["case_id"], reason=case["decision"]["reason"])
        else:
            register.rows.append(dict(fragment_id=case["case_id"], locator=case["locator"], offsets=[],
                                      material="missing", status=status, case_id=case["case_id"],
                                      reason=case["decision"]["reason"]))
    if cases:
        raise ValueError(f"В разметке отсутствуют случаи: {sorted(cases)}")
    for volume, first in (("卷01", 1), ("卷02", 31)):
        _, start, end, _ = bounds[volume]
        claim_units(register, jing_boundaries(register, start, end, first), ignored)
    for volume, cuts in decisions["boundaries"].items():
        _, _, end, _ = bounds[volume]
        claim_units(register, [(a, b, n, layer, p) for (a, n, layer, p), (b, *_)
                               in zip(cuts, cuts[1:] + [[end]])], ignored)
    for item in decisions["semantic"]:
        register.include(item["offsets"], item["hexagram"], item["layer"], item.get("line", 0),
                         variant=f'{"note" if item.get("commentary") else "lemma"}-c{item["offsets"][0][0]}',
                         commentary=item.get("commentary", False), related=item.get("related_keys", ()))
    head = bounds[VOLUMES[0]][0]
    tail = bounds[VOLUMES[-1]][-1]
    register.row([(0, head)], "reference", "excluded", reason="Оглавления, 提要 и 序.")
    register.row([(tail, len(source))], "reference", "excluded", reason="卷末上・下 и сводная редакция для сверки.")
    for volume, (a, start, end, b) in bounds.items():
        register.row([(a, start)], "layout", "excluded", reason="Шапка тома и навигация.")
        fill_section(register, start, end,
                     "Справочное пояснение, служебная разметка или участок без самостоятельной привязки.")
        register.row([(end, b)], "layout", "excluded", reason="Колофон, навигация и сведения о лицензии.")
    register.finish()
    register.check_applied_corrections()
    assert {r for row in register.rows for r in row.get("relocation_ids", ())} == {
        item["id"] for item in register.relocations
    }
    return register, bounds


def artifacts(register, bounds, index):
    records = [record for record, _ in register.entries.values()]
    existing_qian = {r["id"] for r in index["records"]
                     if r["source_id"] == SOURCE_ID and r["hexagram"] == 1
                     and r["layer"] == "jing" and not r["id"].endswith(":lemma")}
    assert existing_qian <= register.entries.keys(), existing_qian - register.entries.keys()
    index["records"] = replace_source_records(index["records"], {SOURCE_ID}, records)
    documents = {"knowledge/index.json": dump(index)}
    documents[REGISTRY] = dump({
        "source_id": SOURCE_ID, "source_sha256": SOURCE_SHA,
        "coordinate_convention": "Смещения Unicode с нуля, полуоткрытые, после приведения CRLF к LF.",
        "counts": dict(Counter(r["status"] for r in register.rows)),
        "volumes": [{"section": volume, "lines": [register.line(a), register.line(b - 1)]}
                    for volume, (a, _, _, b) in bounds.items()],
        "relocations": register.relocations,
        "corrections": [item["id"] for item in register.corrections],
        "fragments": sorted(register.rows, key=lambda row: row["locator"][0]["ranges"][0][0]),
    })
    files = defaultdict(list)
    for record, body in register.entries.values():
        files[record["hexagram"]].append(f'<a id="{record["anchor"]}"></a>\n\n'
                                        f'## {record["key"]} · {record["layer"]}\n\n{body}')
    for number, blocks in files.items():
        figure = register.figures[number - 1]
        head = f'# {number:02} · {figure["name_zh"]} {figure["symbol"]} · 原本周易本義\n\n'
        head += "[Исходный Markdown](../../../sources/zhu-xi/text.md) · "
        head += "[CC BY-SA 4.0 для электронной редакции Wikisource](https://creativecommons.org/licenses/by-sa/4.0/).\n\n"
        documents[f"knowledge/hexagrams/{number:02}/zhu-xi.md"] = head + "\n\n".join(blocks) + "\n"
    return documents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    index = load("knowledge/index.json")
    register, bounds = assemble(index, load(REVIEWS))
    for file, text in artifacts(register, bounds, index).items():
        path = ROOT / file
        if args.check:
            assert path.read_text(encoding="utf-8") == text, file
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
    print(len(register.entries), dict(Counter(row["status"] for row in register.rows)))


if __name__ == "__main__":
    main()
