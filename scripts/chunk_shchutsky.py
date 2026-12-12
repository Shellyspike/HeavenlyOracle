"""Build the local private corpus of the 1993 Shchutsky edition."""

import argparse
from collections import Counter, defaultdict
from bisect import bisect_right
from hashlib import sha256
import re

from chunk_zhouyi import ROOT, dump, load, target, validate_journal


SOURCE_ID = "shchutsky-1993"
SOURCE = "sources_private/shchutsky-1993/text.md"
PRIVATE = "knowledge_private"
INDEX = f"{PRIVATE}/index.json"
JOURNAL = f"{PRIVATE}/chunking_review.json"
REGISTER = f"{PRIVATE}/review/shchutsky-processing.json"
DECISIONS = f"{PRIVATE}/review/shchutsky-decisions.json"
BASE = "https://psylib.org.ua/books/shchu01/"
REFERENCE = re.compile(r'#refer-s(\d+)')
NOTE = re.compile(r'^(\d+)\. <a id="refer-s(\d+)"></a>\s*(.*)')
SIGNATURES = {"А.К.": "А. И. Кобзев", "Н.К.": "Н. И. Конрад", "Ю.Щ.": "Ю. К. Щуцкий"}
SECTIONS = (
    ("txt25", "second-layer", 16600, 16887, r"^<№\s*(\d+)>\s*", None),
    ("txt26", "third-layer", 16909, 18215, r"^#### <№\s*(\d+)>\s*", r"^([1-6])\. "),
    ("txt27", "third-layer", 18233, 19783, r"^#### <№\s*(\d+)>\s*", r"^([1-6])\. "),
    ("txt28", "shchutsky-reading", 19835, 25643, r"^#### \[№\s*(\d+)\]\s*", r"^#### ([1-6])$"),
    ("txt29", "shchutsky-reading", 25661, 31801, r"^#### \[№\s*(\d+)\]\s*", r"^#### ([1-6])$"),
)
SPECIAL = {("third-layer", 1): 16946, ("third-layer", 2): 16999,
           ("shchutsky-reading", 1): 19977, ("shchutsky-reading", 2): 20198}


class Register:
    def __init__(self, index, decisions, journal):
        data = (ROOT / SOURCE).read_bytes()
        self.digest = sha256(data).hexdigest()
        assert self.digest == index["source_files"][SOURCE]
        self.lines = data.decode("utf-8").splitlines()
        self.index = index
        self.decisions = decisions
        self.journal = journal
        self.rows = []
        self.entries = {}
        self.references = defaultdict(list)
        self.sections = [(1, "index"), *((i, m[1]) for i, line in enumerate(self.lines, 1)
                                          if (m := re.fullmatch(r'<a id="(txt\d+|refer)"></a>', line)))]
        self.section_starts = [line for line, _ in self.sections]

    def body(self, a, b):
        return "\n".join(self.lines[a - 1:b])

    def trim(self, a, b):
        while a <= b and not self.lines[a - 1].strip():
            a += 1
        while a <= b and not self.lines[b - 1].strip():
            b -= 1
        return a, b

    def locator(self, a, b, section, *, note=None):
        url = f"{BASE}{section}.htm" if note is None else f"{BASE}refer.htm#s{note}"
        loc = dict(path=SOURCE, ranges=[[a, b]], section=section, source_urls=[url], printed_pages=[])
        if note is not None:
            loc["anchor"] = f"refer-s{note}"
        return [loc]

    def row(self, a, b, status, material, locator, **fields):
        self.rows.append(dict(fragment_id=f"shchutsky-l{a}", status=status, material=material,
                              locator=locator, **fields))

    def include(self, a, b, body, number, layer, position, section,
                *, note=None, author=None, related=(), kind="judgment", case_id=None, variant=""):
        key, kind, extra = target(number, position, kind)
        material = ("commentary" if note else "interpretation" if layer == "shchutsky-reading" else "translation")
        identity = f"{SOURCE_ID}:{layer}:{key}" + (f":s{note}{variant}" if note else "")
        locator = self.locator(a, b, section, note=note)
        record = dict(id=identity, key=key, source_id=SOURCE_ID, hexagram=number, layer=layer,
                      material=material, kind=kind, file=f"hexagrams/{number:02}/{SOURCE_ID}.md",
                      anchor=identity.replace(":", "-"), locator=locator, **extra)
        if kind == "book-note":
            record["scope"] = "book"
        if author and author != self.index["sources"][SOURCE_ID]["author"]:
            record["author"] = author
        if related_keys := sorted(set(related) - {key}):
            record["related_keys"] = related_keys
        if note is None:
            for repair in self.decisions["link_repairs"]:
                if a <= repair["line"] <= b:
                    assert repair["original"] in self.lines[repair["line"] - 1]
                    assert body.count(repair["original"]) == 1
                    body = body.replace(repair["original"], repair["replacement"])
            for hit in dict.fromkeys(REFERENCE.findall(body)):
                self.references[int(hit)].append(key)
        relative = f"../../../{SOURCE}"
        body = re.sub(r"\]\(#(refer-s\d+)\)", lambda m: f"]({relative}#{m[1]})", body)
        body = body.replace('src="original/', 'src="../../../sources_private/shchutsky-1993/original/')
        assert body.strip() and identity not in self.entries
        self.entries[identity] = (record, body)
        fields = {"case_id": case_id} if case_id else {}
        self.row(a, b, "included", material, locator, chunk_ids=[identity], **fields)

    def exclude(self, a, b, section, reason, *, note=None, status="excluded", case_id=None):
        loc = self.locator(a, b, section, note=note) if section else [
            dict(path=SOURCE, ranges=[[a, b]], source_urls=[BASE + "index.htm"], printed_pages=[])]
        fields = {"case_id": case_id} if case_id else {}
        self.row(a, b, status, "reference", loc, reason=reason, **fields)

    def fill(self):
        ranges = sorted(row["locator"][0]["ranges"][0] for row in self.rows)
        cursor = 1
        for a, b in [*ranges, (len(self.lines) + 1, len(self.lines))]:
            assert a >= cursor, (a, cursor)
            while a > cursor:
                index = bisect_right(self.section_starts, cursor) - 1
                _, section = self.sections[index]
                next_section = self.section_starts[index + 1] if index + 1 < len(self.sections) else a
                stop = min(a, next_section)
                self.exclude(cursor, stop - 1, section,
                             "Справочный раздел, служебная разметка или пробельные строки.")
                cursor = stop
            cursor = b + 1


def structure(register):
    seen = defaultdict(list)
    for section, layer, begin, end, figure_pattern, line_pattern in SECTIONS:
        figures = [(line, match) for line in range(begin, end)
                   if (match := re.match(figure_pattern, register.lines[line - 1]))]
        for (start, marker), (stop, _) in zip(figures, figures[1:] + [(end, None)]):
            number = int(marker[1])
            seen[layer].append(number)
            if layer == "shchutsky-reading":
                for note in REFERENCE.findall(register.lines[start - 1]):
                    register.references[int(note)].append(f"{number:02}:hexagram")
            cuts = [(start, 0)]
            if line_pattern:
                cuts.extend((line, int(match[1])) for line in range(start + 1, stop)
                            if (match := re.match(line_pattern, register.lines[line - 1])))
                assert [position for _, position in cuts] == list(range(7))
            if special := SPECIAL.get((layer, number)):
                cuts.append((special, 7))
            for (a, position), (b, _) in zip(cuts, cuts[1:] + [(stop, None)]):
                skip = layer == "shchutsky-reading" and position in range(7)
                a, b = register.trim(a + int(skip), b - 1)
                body = register.body(a, b)
                if position == 0 and layer != "shchutsky-reading":
                    body = re.sub(figure_pattern, "", body, count=1)
                    if layer == "third-layer":
                        body = re.sub(r"^(?:<img[^>]+>\s*)+", "", body)
                elif layer == "third-layer":
                    body = re.sub(r"^[1-6]\. ", "", body, count=1)
                    body = re.sub(r"(?m)^ {1,3}", "", body)
                register.include(a, b, body, number, layer, position, section)
    assert all(numbers == list(range(1, 65)) for numbers in seen.values())


def notes(register):
    cases = {case["case_id"]: case for case in register.journal["cases"]}
    source_notes = {int(match[1]): (line, match[3]) for line, text in enumerate(register.lines, 1)
                    if (match := NOTE.match(text)) and match[1] == match[2]}
    selected = register.decisions["notes"]
    assert {str(n) for n in register.references} | {"704"} == selected.keys()
    for label, parts in selected.items():
        number = int(label)
        first, _ = source_notes[number]
        for item in parts:
            a, b = item["lines"]
            section = f"refer.htm / примечание {number}"
            if "exclude" in item:
                register.exclude(a, b, section, item["exclude"], note=number)
                continue
            keys = item.get("keys") or list(dict.fromkeys(register.references[number]))
            related = list(dict.fromkeys(keys[1:] + item.get("related_keys", [])))
            author = item.get("author")
            case_id = item.get("case_id")
            original = register.body(a, b)
            if case_id:
                case = cases.pop(case_id)
                assert case["locator"] == register.locator(a, b, section, note=number)
                assert case["original_text"] == original
                decision = case["decision"]
                if decision["status"] != "approved":
                    register.exclude(a, b, section, decision["reason"], note=number,
                                     status=decision["status"], case_id=case_id)
                    continue
                option = next(option for option in case["options"] if option["id"] == decision["selected_option"])
                author = option.get("author") or decision.get("fragment_author")
                assert author, case_id
            body = NOTE.sub(r"\3", original, count=1) if a == first else original
            body = re.sub(r"(?m)^ {5}", "", body)
            h, kind, *extra = keys[0].split(":")
            position = int(extra[0]) if kind == "line" else 7 if kind == "special" else 0
            register.include(a, b, body, int(h), "edition-note", position, section,
                             note=number, author=author, related=related, kind=kind,
                             case_id=case_id, variant=f":l{a}" if a != first else "")
    assert not cases


def assemble(index, decisions, journal):
    validate_journal(journal, "private")
    register = Register(index, decisions, journal)
    assert decisions["source_sha256"] == register.digest
    structure(register)
    notes(register)
    register.fill()
    return register


def artifacts(register):
    index = dict(register.index, records=[record for record, _ in register.entries.values()])
    files = defaultdict(list)
    for record, body in register.entries.values():
        files[record["hexagram"]].append(f'<a id="{record["anchor"]}"></a>\n\n'
                                        f'## {record["key"]} · {record["layer"]}\n\n{body}')
    result = {INDEX: dump(index), REGISTER: dump({
        "source_id": SOURCE_ID, "source_sha256": register.digest,
        "sections": [dict(section=section, lines=[start, stop - 1], source_url=f"{BASE}{section}.htm")
                     for (start, section), stop in zip(register.sections,
                         register.section_starts[1:] + [len(register.lines) + 1])],
        "link_repairs": register.decisions["link_repairs"],
        "counts": dict(Counter(row["status"] for row in register.rows)),
        "fragments": sorted(register.rows, key=lambda row: row["locator"][0]["ranges"][0][0]),
    })}
    for number, blocks in files.items():
        figure = index["hexagrams"][number - 1]
        title = f'# {number:02} · {figure["name_zh"]} {figure["symbol"]} · Ю. К. Щуцкий\n\n'
        result[f"{PRIVATE}/hexagrams/{number:02}/{SOURCE_ID}.md"] = title + "\n\n".join(blocks) + "\n"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    register = assemble(load(INDEX), load(DECISIONS), load(JOURNAL))
    for file, value in artifacts(register).items():
        path = ROOT / file
        if args.check:
            assert path.read_text(encoding="utf-8") == value, file
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8", newline="\n")
    print(Counter(record["layer"] for record, _ in register.entries.values()))


if __name__ == "__main__":
    main()
