"""Build the corpus of Legge's 1882 translation from the proofread transcription."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
from html import unescape
import re

from chunk_wang import replace_source_records
from chunk_zhouyi import ROOT, dump, load, target, validate_journal


SOURCE_ID = "legge-1882"
SOURCE = "sources/legge-1882/proofread-1882.md"
REGISTRY = "docs/chunking/legge-processing.json"
DECISIONS = "scripts/legge_decisions.json"
BASE_URL = "https://theemeraldtablet.com/books/legge-i-ching-1882/"
NOTE = re.compile(r'<li id="([^"]+)"><sup>\d+</sup>\s*(.*?)</li>', re.S)
PAGE = re.compile(r"\[([1-9]\d{0,2}|[ivxlcdm]+)\]")
LAYOUT = re.compile(r"^(?:#{1,6} |〈the hexagram:|<ol\b|</ol>|!\[)")
ROMAN = re.compile(r"^([IVXLC]+)\.\s+")
NUMBER = re.compile(r"^(?:Chapter [IVXLC]+\. )?(\d+)\.\s+")
APPENDICES = {
    2820: (1, 1), 3187: (1, 2), 3656: (2, 1), 4358: (2, 2),
    5210: (3, 1), 5530: (3, 2), 5795: (4, 1), 5908: (4, 2),
    5936: (5, 1), 6049: (6, 1), 6071: (6, 2), 6115: (7, 1),
}
FRONT_MATTER = {9: "preface", 47: "introduction-1", 161: "introduction-2",
                379: "introduction-3", 745: "plates"}


def roman_number(value):
    numbers = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    digits = [numbers[char] for char in value] + [0]
    return sum(-first if first < second else first for first, second in zip(digits, digits[1:]))


def without_pages(value):
    # Within-word markers were already joined in the proofread source.
    return "\n".join(PAGE.sub("", re.sub(r" " + PAGE.pattern + r" ", " ", line))
                     for line in value.splitlines() if not PAGE.fullmatch(line.strip())).strip()


class Register:
    def __init__(self, source, digest, index, decisions):
        self.source = source
        self.digest = digest
        self.index = index
        self.decisions = decisions
        self.lines = source.splitlines(keepends=True)
        self.starts = [0, *(match.end() for match in re.finditer("\n", source))]
        self.notes = {m[1]: m for m in NOTE.finditer(source)}
        self.note_lines = {i for m in self.notes.values()
                           for i in range(self.line(m.start()), self.line(m.end() - 1) + 1)}
        self.pages = list(PAGE.finditer(source, self.starts[764]))
        self.page_starts = [m.start() for m in self.pages]
        self.sections = {}
        self.rows = []
        self.entries = {}
        self.pilot = {r["id"]: r for r in index["records"]
                      if r["source_id"] == SOURCE_ID and r["hexagram"] == 1
                      and (r["layer"] == "jing" or r["id"].split(":")[-1] in
                           {"text", "lines", "numbers", "attributes", "dragon", "6", "yong9"})}
        self.pilot_notes = {r["locator"][0]["anchor"]: r for r in self.pilot.values()
                            if r["layer"] == "translator-note"}

    def line(self, offset):
        return bisect_right(self.starts, offset)

    def span(self, line, skip=0):
        return [self.starts[line - 1] + skip, self.starts[line - 1] + len(self.lines[line - 1].rstrip("\n"))]

    def body_lines(self, begin, end):
        for line in range(begin, end):
            raw = self.lines[line - 1].strip()
            if raw and line not in self.note_lines and not LAYOUT.match(raw) and not PAGE.fullmatch(raw):
                yield line, self.lines[line - 1].rstrip("\n")

    def locator(self, spans, *, anchor=None):
        title, url = self.sections[self.line(spans[0][0])]
        loc = dict(path=SOURCE, ranges=[[self.line(a), self.line(b - 1)] for a, b in spans],
                   section=title, source_urls=[url], printed_pages=[])
        if anchor:
            loc["anchor"] = anchor
            loc["printed_pages"] = self.decisions["note_pages"].get(anchor, [])
            loc["source_urls"].extend(self.decisions["note_scans"].get(anchor, []))
            return [loc]
        for a, b in spans:
            first = bisect_right(self.page_starts, a) - 1
            last = bisect_right(self.page_starts, b - 1) - 1
            if first < 0:
                continue
            left, right = self.pages[first][1], self.pages[last][1]
            loc["printed_pages"].append(dict(start=left, end=right))
        pages = []
        for span in loc["printed_pages"]:
            if pages and span == pages[-1]:
                continue
            if (pages and span["start"].isdigit() and pages[-1]["end"].isdigit()
                    and int(span["start"]) <= int(pages[-1]["end"]) + 1):
                pages[-1]["end"] = span["end"]
            else:
                pages.append(span)
        loc["printed_pages"] = pages
        return [loc]

    def include(self, spans, number, layer, position=0, kind="hexagram",
                *, notes=(), variant=None, related=(), mapping_note=None, scans=(), case_id=None):
        key, kind, extra = target(number, position, kind)
        suffix = key if not variant else f"{key}:{variant}"
        identity = f"{SOURCE_ID}:{layer}:{suffix}"
        anchor = notes[0][1] if notes else None
        if anchor in self.pilot_notes:
            identity = self.pilot_notes[anchor]["id"]
        locator = ([self.locator([span], anchor=note[1])[0] for span, note in zip(spans, notes, strict=True)]
                   if notes else self.locator(spans))
        locator[0]["source_urls"].extend(scans)
        record = dict(id=identity, key=key, source_id=SOURCE_ID, hexagram=number,
                      layer=layer, kind=kind, material="commentary" if notes else "translation",
                      file=f"hexagrams/{number:02}/{SOURCE_ID}.md",
                      anchor=identity.replace(":", "-"), locator=locator)
        record.update(extra)
        if kind == "book-note":
            record["scope"] = "book"
        related_keys = list(dict.fromkeys(k for k in related if k != key))
        if related_keys:
            record["related_keys"] = related_keys
        if mapping_note:
            record["mapping_note"] = mapping_note
        if notes:
            body = "\n\n".join(without_pages(unescape(note[2].replace("<br/>", "\n").replace("<br />", "\n")))
                               for note in notes)
        else:
            parts = []
            previous_end = None
            for a, b in spans:
                separator = "\n" if previous_end is not None and self.source[previous_end:a] == "\n" else "\n\n"
                if parts:
                    parts.append(separator)
                raw = self.source[a:b]
                parts.append(without_pages(raw) + ("  " if raw.endswith("  ") else ""))
                previous_end = b
            body = "".join(parts).rstrip()
        assert body and identity not in self.entries, identity
        self.entries[identity] = (record, body)
        self.rows.append(dict(fragment_id=f"legge-c{spans[0][0]}", offsets=spans,
                              locator=locator, status="included", material=record["material"], chunk_ids=[identity]))
        if case_id:
            self.rows[-1]["case_id"] = case_id

    def exclude(self, spans, reason, *, anchor=None, status="excluded", case_id=None):
        row = dict(fragment_id=f"legge-c{spans[0][0]}", offsets=spans,
                   locator=self.locator(spans, anchor=anchor), status=status, material="reference",
                   reason=reason)
        if case_id:
            row["case_id"] = case_id
        self.rows.append(row)

    def fill(self):
        claimed = sorted((a, b) for r in self.rows for a, b in r["offsets"])
        cursor = 0
        for a, b in [*claimed, (len(self.source), len(self.source))]:
            assert cursor <= a <= b, (self.line(cursor), self.line(a))
            while cursor < a:
                line = self.line(cursor)
                end = min(a, self.starts[line] if line < len(self.starts) else a)
                reason = "Разметка, печатная отметка или пробел."
                if self.source[cursor:end].strip() and not LAYOUT.match(self.source[cursor:end].strip()):
                    reason = "Справочный материал по правилам отбора либо структурная метка параграфа."
                end_line = self.line(end)
                while end < a and end_line in self.sections and self.sections[end_line] == self.sections[line]:
                    next_end = min(a, self.starts[end_line] if end_line < len(self.starts) else a)
                    if next_end == end:
                        break
                    end = next_end
                    end_line = self.line(end)
                self.exclude([[cursor, end]], reason)
                cursor = end
            cursor = b


def structure(register):
    total = len(register.lines) + 1
    settings = [(1, "Вводные материалы", BASE_URL)]
    for line, text in enumerate(register.lines, 1):
        if line in FRONT_MATTER:
            settings.append((line, text[3:].strip(), f"{BASE_URL}{FRONT_MATTER[line]}/"))
        elif 765 <= line < 2820 and text.startswith("## "):
            number = roman_number(ROMAN.match(text[3:])[1])
            settings.append((line, text[3:].strip(), f"{BASE_URL}hexagram-{number}/"))
        elif line in APPENDICES:
            a, b = APPENDICES[line]
            suffix = f"appendix-{a}-{b}" if a <= 4 or a == 6 else f"appendix-{a}"
            settings.append((line, text[3:].strip(), f"{BASE_URL}{suffix}/"))
        elif line == 6199:
            settings.append((line, text[3:].strip(), f"{BASE_URL}transliteration/"))
    for (line, title, url), (end, *_) in zip(settings, settings[1:] + [(total,)]):
        for position in range(line, end):
            register.sections[position] = title, url
    register.section_catalog = [
        {"section": title, "lines": [start, end - 1], "url": url}
        for (start, title, url), (end, *_) in zip(settings[1:], settings[2:] + [(total,)])
    ]
    return [line for line, _, url in settings if "/hexagram-" in url] + [2820]


def core(register, main):
    for number, (a, b) in enumerate(zip(main, main[1:]), 1):
        paragraphs = list(register.body_lines(a, b))
        assert [int(NUMBER.match(t)[1]) for _, t in paragraphs[1:]] == list(range(1, 8 if number < 3 else 7))
        for position, (line, text) in enumerate(paragraphs):
            register.include([register.span(line, NUMBER.match(text).end() if position else 0)],
                             number, "jing", position, "judgment")


def appendices(register):
    for start, end in [(2820, 3187), (3187, 3656), (3656, 4358), (4358, 5210),
                       (5795, 5908), (5908, 5936)]:
        appendix, section = APPENDICES[start]
        lines = dict(register.body_lines(start, end))
        groups = defaultdict(list)
        number = section if appendix == 4 else 0
        position = 0
        for line in range(start, end):
            if line in lines:
                raw = lines[line]
                roman = ROMAN.match(raw) if appendix != 4 else None
                skip = roman.end() if roman else 0
                if roman:
                    number = roman_number(roman[1])
                    position = 0
                tag = NUMBER.match(raw[skip:])
                if appendix == 2 and tag:
                    position = int(tag[1])
                if appendix == 4 and tag:
                    position = int(tag[1])
                if tag:
                    skip += tag.end()
                groups[number, position].append(register.span(line, skip))
        wenyan = defaultdict(list)
        for (number, position), spans in groups.items():
            if appendix == 4:
                wenyan[number, wenyan_position(number, position)].extend(spans)
            else:
                layer = "tuan" if appendix == 1 else "xiao-xiang" if position else "da-xiang"
                register.include(spans, number, layer, position, "judgment" if appendix == 1 else "hexagram")
        for (number, position), spans in wenyan.items():
            register.include(spans, number, "wenyan", position, "judgment")


def wenyan_position(number, paragraph):
    if number == 2:
        return max(0, paragraph - 4)
    if paragraph <= 3 or 24 <= paragraph <= 29:
        return 0
    if paragraph <= 9:
        return paragraph - 3
    if paragraph <= 16:
        return paragraph - 9
    if paragraph <= 23:
        return paragraph - 16
    return min(6, paragraph - 29)


def decode_key(key):
    number, kind, *value = key.split(":")
    return int(number), kind, (int(value[0]) if kind == "line" else 7 if kind == "special" else 0)


def apply_case(register, cases, spans, case_id, *, anchor=None):
    case = cases.pop(case_id, None)
    if not case:
        return None, False
    assert case["locator"] == register.locator(spans, anchor=anchor), case_id
    assert case["original_text"] == "\n".join(register.source[a:b] for a, b in spans), case_id
    decision = case["decision"]
    if decision["status"] in {"pending", "excluded"}:
        register.exclude(spans, decision.get("reason", case["reason"]),
                         anchor=anchor, status=decision["status"], case_id=case_id)
        return None, True
    return next(option for option in case["options"] if option["id"] == decision["selected_option"]), False


def include_selected(register, cases):
    for item in register.decisions["passages"]:
        spans = []
        for span in item["spans"]:
            line, *selection = span
            a, b = register.span(line)
            if not selection:
                raw = register.source[a:b]
                label = re.match(r"^(?:Chapter [IVXLC]+\. )?\d+(?:(?:, ?|-)\d+)?\.\s+", raw)
                if label and item["layer"] != "zagua":
                    a += label.end()
            else:
                original = selection[0]
                raw = register.source[a:b]
                index = raw.index(original)
                assert raw.count(original) == 1, span
                a, b = a + index, a + index + len(original)
            spans.append([a, b])
        number, kind, position = decode_key(item["key"])
        case_id = item.get("case_id")
        if case_id:
            option, blocked = apply_case(register, cases, spans, case_id)
            if blocked:
                continue
            assert option, case_id
            number, kind, position = decode_key(option["key"])
        register.include(spans, number, item["layer"], position, kind,
                         variant=f'l{item["spans"][0][0]}-c{spans[0][0]}',
                         related=item.get("related_keys", ()), mapping_note=item.get("mapping_note"),
                         scans=item.get("scans", ()), case_id=case_id)


def classify_notes(register, cases):
    decisions = register.decisions["notes"]
    assert set(decisions) <= register.notes.keys()
    continuations = {anchor for decision in decisions.values() for anchor in decision.get("continued_anchors", ())}
    for anchor, note in register.notes.items():
        line = register.line(note.start())
        if line < 765 or line >= 6199 or 5936 <= line < 6049:
            continue
        if anchor in continuations:
            continue
        spans = [[note.start(), note.end()]]
        case_id = f"legge-{anchor}"
        option, blocked = apply_case(register, cases, spans, case_id, anchor=anchor)
        if blocked:
            continue
        item = decisions[anchor]
        if anchor in register.pilot_notes:
            item = {**item, "key": register.pilot_notes[anchor]["key"]}
        if option:
            item = {"key": option["key"], "related_keys": option.get("related_keys", ())}
        if "key" not in item:
            register.exclude(spans, item["excluded"], anchor=anchor)
            continue
        number, kind, position = decode_key(item["key"])
        notes = [note, *(register.notes[a] for a in item.get("continued_anchors", ()))]
        spans = [[n.start(), n.end()] for n in notes]
        register.include(spans, number, "translator-note", position, kind,
                         notes=notes, variant=anchor, related=item.get("related_keys", ()),
                         mapping_note=item.get("mapping_note"), case_id=case_id if option else None)


def assemble(index, journal):
    validate_journal(journal, "public")
    data = (ROOT / SOURCE).read_bytes()
    digest = sha256(data).hexdigest()
    decisions = load(DECISIONS)
    assert digest == decisions["source_sha256"] == index["source_files"][SOURCE]
    register = Register(data.decode("utf-8").replace("\r\n", "\n"), digest, index, decisions)
    core(register, structure(register))
    appendices(register)
    cases = {item["case_id"]: item for item in journal["cases"] if item["source_id"] == SOURCE_ID}
    classify_notes(register, cases)
    include_selected(register, cases)
    assert not cases, sorted(cases)
    register.fill()
    assert register.pilot.keys() <= register.entries.keys(), set(register.pilot) - register.entries.keys()
    return register


def artifacts(register):
    index = register.index
    index["records"] = replace_source_records(index["records"], {SOURCE_ID},
                                              [r for r, _ in register.entries.values()])
    documents = {"knowledge/index.json": dump(index), REGISTRY: dump({
        "source_id": SOURCE_ID, "source_sha256": register.digest,
        "coordinate_convention": "Смещения Unicode с нуля, полуоткрытые, после приведения CRLF к LF.",
        "counts": dict(Counter(r["status"] for r in register.rows)),
        "sections": register.section_catalog,
        "fragments": sorted(register.rows, key=lambda row: row["offsets"][0][0]),
    })}
    files = defaultdict(list)
    for record, body in register.entries.values():
        files[record["hexagram"]].append(f'<a id="{record["anchor"]}"></a>\n\n'
                                        f'## {record["key"]} · {record["layer"]}\n\n{body}')
    for number, blocks in files.items():
        figure = index["hexagrams"][number - 1]
        head = f'# {number:02} · {figure["name_zh"]} {figure["symbol"]} · The Yî King\n\n'
        head += "[Исходный Markdown](../../../sources/legge-1882/proofread-1882.md) · "
        head += f"[Вычитанная публикация]({BASE_URL}) · [Условия использования](https://theemeraldtablet.com/license/).\n\n"
        documents[f"knowledge/hexagrams/{number:02}/{SOURCE_ID}.md"] = head + "\n\n".join(blocks) + "\n"
    return documents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    register = assemble(load("knowledge/index.json"), load("docs/chunking_review.json"))
    for file, value in artifacts(register).items():
        path = ROOT / file
        if args.check:
            assert path.read_text(encoding="utf-8") == value, file
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8", newline="\n")
    print(Counter(r["layer"] for r, _ in register.entries.values()))


if __name__ == "__main__":
    main()
