"""Reconcile the Wang Bi and Han Kangbo edition with the knowledge corpus."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
import re

from chunk_zhouyi import CORRECTIONS, ROOT, dump, encode_source_url, load, target, validate_journal


SOURCE = "sources/wang-bi-han-kangbo/text.md"
SOURCE_SHA = "d3f0b661589554c1a52b24fc0ed1d5081586ba53b632c06f8f19136d24a2a9c6"
FIGURE = re.compile(r"(?m)^[䷀-䷿]〈[^〉]+〉")
NOTE = re.compile(r"〈[^〈〉]*〉")
IMAGE = re.compile(r"!\[[^\]]+\]\([^\n)]+\)")
AUTHOR = "Хань Канбо 韓康伯"
REVIEW = "docs/chunking_review.json"
REGISTRY = "docs/chunking/wang-processing.json"
ANNOTATIONS = "scripts/wang_decisions.json"
CORRECTIONS_FILE = "docs/chunking/wang-corrections.json"
SUPPLEMENT_ID = "han-kangbo-siku"
SUPPLEMENT_PATH = "sources/zhouyi-siku-han/juan08-huan.md"
SUPPLEMENT_URL = "https://zh.wikisource.org/w/index.php?title=周易註_(四庫全書本)/卷08&oldid=9741375"
SUPPLEMENT_SHA = "d3d1c2303d5d50a9a5b0905ecdc7e7b79b0b50ce1ba893e08fbd4b22a3618b3a"


def compact(text):
    return re.sub(r"\s+", "", text)


def replace_source_records(current, source_ids, replacement):
    first = next((i for i, record in enumerate(current) if record["source_id"] in source_ids), len(current))
    return current[:first] + replacement + [record for record in current[first:]
                                             if record["source_id"] not in source_ids]


def read_source():
    data = (ROOT / SOURCE).read_bytes()
    if sha256(data).hexdigest() != SOURCE_SHA:
        raise ValueError("Разметка привязана к другой редакции издания.")
    return data.decode("utf-8").replace("\r\n", "\n")


def plain(text, start, end):
    parts = []
    offsets = []
    cursor = start
    for markup in re.finditer(r"〈[^〈〉]*〉|!\[[^\]]+\]\([^\n)]+\)", text[start:end]):
        stop = start + markup.start()
        for offset in range(cursor, stop):
            if not text[offset].isspace():
                parts.append(text[offset])
                offsets.append(offset)
        cursor = start + markup.end()
    for offset in range(cursor, end):
        if not text[offset].isspace():
            parts.append(text[offset])
            offsets.append(offset)
    return "".join(parts), offsets


def markers(body, bits, number):
    if number == 1:
        words = ["初九濳", "九二見", "九三君子終", "九四或", "九五飛", "上九亢", "用九見",
                 "彖曰", "象曰", "潛龍勿用", "見龍在田", "終日乾乾", "或躍在淵", "飛龍在天",
                 "亢龍有悔", "用九天德", "文言曰"]
        kinds = [("jing", n) for n in range(1, 8)] + [("tuan", 0), ("da-xiang", 0)]
        kinds += [("xiao-xiang", n) for n in range(1, 8)] + [("wenyan", 0)]
        cursor = 0
        for word, (layer, position) in zip(words, kinds):
            cursor = body.index(word, cursor)
            yield cursor, layer, position
            cursor += len(word)
        yield from wenyan_markers(body, cursor, number)
        return
    wen = body.find("文言曰")
    core = body if wen == -1 else body[:wen]
    symbols = list(re.finditer("象曰", core))
    if number == 62:
        tuan = symbols.pop(0).start()
    else:
        tuan = core.index("彖曰")
    yield tuan, "tuan", 0
    assert len(symbols) == 7 + (number == 2), (number, len(symbols))
    yield symbols[0].start(), "da-xiang", 0
    for i, (previous, following) in enumerate(zip(symbols, symbols[1:]), 1):
        if i == 7:
            label = "用六"
        elif (number, i) == (61, 5):
            label = "丸五"
        else:
            polarity = "九" if bits[i - 1] else "六"
            ordinal = "初二三四五上"[i - 1]
            label = ordinal + polarity if i in (1, 6) else polarity + ordinal
        between = core[previous.end():following.start()]
        offset = between.replace("𥘉", "初").rfind(label)
        assert offset >= 0, (number, i, between)
        yield previous.end() + offset, "jing", i
        yield following.start(), "xiao-xiang", i
    if wen != -1:
        yield wen, "wenyan", 0
        yield from wenyan_markers(body, wen + 3, number)


def wenyan_markers(body, cursor, number):
    cycles = (
        (("初九曰", "九二曰", "九三曰", "九四曰", "九五曰", "上九曰"), (1, 2, 3, 4, 5, 6)),
        (("濳龍勿用下也", "見龍在田時舎", "終日乾乾行事", "或躍在淵自試", "飛龍在天上治",
          "亢龍有悔窮", "乾元用九天下"), (1, 2, 3, 4, 5, 6, 7)),
        (("潛龍勿用陽氣", "見龍在田天下", "終日乾乾與時", "或躍在淵乾道", "飛龍在天乃位",
          "亢龍有悔與時", "乾元用九乃見"), (1, 2, 3, 4, 5, 6, 7)),
        (("乾元者始而亨", "君子以成德爲行", "君子學以聚之", "九三重剛", "九四重剛",
          "夫大人者", "亢之爲言"), (0, 1, 2, 3, 4, 5, 6)),
    ) if number == 1 else (
        (("積善之家", "直其正也", "隂雖有美", "天地變化草", "君子黃中通理", "隂疑於陽必戰"),
         (1, 2, 3, 4, 5, 6)),
    )
    for words, positions in cycles:
        for word, position in zip(words, positions):
            cursor = body.index(word, cursor)
            yield cursor, "wenyan", position
            cursor += len(word)


class Register:
    def __init__(self, source, pages, figures, *, source_path=SOURCE, source_id="wang-bi",
                 canonical_author="Древнекитайский канон (текст в редакции 四部叢刊本)"):
        self.source = source
        self.pages = pages
        self.figures = figures
        self.source_path = source_path
        self.source_id = source_id
        self.canonical_author = canonical_author
        self.starts = [0, *(m.end() for m in re.finditer("\n", source))]
        self.volumes = [(0, pages[0]["title"])]
        self.volumes += [(m.start(), m[1]) for m in re.finditer(r"(?m)^## (.+)$", source)][1:]
        self.entries = {}
        self.rows = []
        self.corrections = []
        self.applied = set()

    def line(self, offset):
        return bisect_right(self.starts, offset)

    def load_corrections(self, path, source_sha):
        corrections = load(path)
        if corrections["source"] != self.source_path or corrections["source_sha256"] != source_sha:
            raise ValueError("Corrections refer to another source snapshot")
        previous_end = 0
        seen = set()
        for item in corrections["replacements"]:
            a, b = item["offsets"]
            if (not previous_end <= a < b <= len(self.source)
                    or self.source[a:b] != item["original"]
                    or not all(item.get(field) for field in ("id", "replacement", "reason", "author", "date", "facsimile_url"))
                    or item["id"] in seen or item["status"] != "confirmed"):
                raise ValueError(f'Invalid correction {item["id"]}')
            previous_end = b
            seen.add(item["id"])
        self.corrections = corrections["replacements"]

    def check_applied_corrections(self):
        assert self.applied == {item["id"] for item in self.corrections}

    def locator(self, spans):
        result = []
        for a, b in spans:
            volume = self.volumes[bisect_right(self.volumes, (a, chr(0x10ffff))) - 1][1]
            result.append(dict(path=self.source_path, ranges=[[self.line(a), self.line(b - 1)]],
                               section=volume, source_urls=[encode_source_url(next(p["revision"] for p in self.pages if p["title"] == volume))],
                               printed_pages=[]))
        return result

    def row(self, spans, material, status, **result):
        self.rows.append(dict(fragment_id=f"{self.source_id}-C{spans[0][0]}", locator=self.locator(spans),
                              offsets=spans, material=material, status=status, **result))

    def render(self, span, commentary):
        raw = self.source[slice(*span)]
        for item in reversed(self.corrections):
            a, b = item["offsets"]
            if span[0] <= a < b <= span[1]:
                start = a - span[0]
                raw = raw[:start] + item["replacement"] + raw[b - span[0]:]
                self.applied.add(item["id"])
            elif a < span[1] and span[0] < b:
                raise ValueError(f'Correction crosses a chunk boundary: {item["id"]}')
        if commentary:
            raw = raw[1:-1]
        # Leave Wikisource image labels and links intact, including their spacing.
        parts = re.split(r"(!\[[^\]]+\]\([^\n)]+\))", raw)
        return "".join(part if i % 2 else compact(part) for i, part in enumerate(parts))

    def include(self, spans, number, layer, position, *, commentary=False, han=False,
                variant="", related=(), existing=None):
        general = "hexagram" if layer in {"da-xiang", "xici-shang", "xici-xia", "xugua", "zagua", "wenyan-general"} else "judgment"
        if layer == "wenyan-general":
            layer = "wenyan"
        key, kind, extra = target(number, position, general)
        prefix = "han-kangbo" if han else self.source_id
        material = "commentary" if commentary or layer != "jing" else "original"
        identity = f"{prefix}:{layer}:{key}" + (f":{variant}" if variant else "")
        record = dict(id=identity, key=key, hexagram=number, source_id=self.source_id, material=material,
                      layer=layer, kind=kind, anchor=identity.replace(":", "-"),
                      locator=self.locator(spans), file=f"hexagrams/{number:02}/{prefix}.md", **extra)
        if han:
            record["author"] = AUTHOR
        elif not commentary:
            record["author"] = self.canonical_author
        if related:
            record["related_keys"] = related
        if existing:
            record.update(existing, locator=self.locator(spans))
            identity = record["id"]
        bodies = []
        for i, span in enumerate(spans):
            body = self.render(span, commentary)
            if commentary and i and not compact(self.source[spans[i - 1][1]:span[0]]):
                bodies[-1] += body
            else:
                bodies.append(body)
        assert identity not in self.entries and all(bodies), identity
        self.entries[identity] = (record, "\n\n".join(bodies))
        self.row(spans, material, "included", chunk_ids=[identity],
                 transformation="unwrap-editorial-brackets" if commentary else "join-layout-lines")
        ids = [item["id"] for item in self.corrections for a, b in spans
               if a <= item["offsets"][0] < item["offsets"][1] <= b]
        if ids:
            self.rows[-1]["correction_ids"] = ids
            for loc in record["locator"]:
                for item in self.corrections:
                    url = encode_source_url(item["facsimile_url"])
                    if (item["id"] in ids and url not in loc["source_urls"]
                            and loc["ranges"][0][0] <= self.line(item["offsets"][0]) <= loc["ranges"][0][1]):
                        loc["source_urls"].append(url)
        return identity

    def finish(self):
        claimed = sorted((a, b) for r in self.rows for a, b in r["offsets"])
        cursor = 0
        for a, b in [*claimed, (len(self.source), len(self.source))]:
            assert a >= cursor, (a, cursor)
            if a > cursor:
                assert not self.source[cursor:a].strip(), (self.line(cursor), self.source[cursor:a][:80])
                self.row([(cursor, a)], "layout", "excluded", reason="Пустые строки и пробелы между фрагментами.")
            cursor = b


def apply_note_case(register, case, span, number, layer, position):
    if case["locator"] != register.locator([span]) or case["original_text"] != register.source[slice(*span)]:
        raise ValueError(f'Changed evidence for {case["case_id"]}')
    decision = case["decision"]
    if decision["status"] == "approved":
        register.include([span], number, layer, position, commentary=True,
                         variant=f'case-{register.line(span[0])}')
        if not register.rows[-1].get("correction_ids"):
            raise ValueError(f'Approved reading requires a transcribed correction: {case["case_id"]}')
    else:
        register.row([span], "commentary", decision["status"], reason=decision["reason"])
    register.rows[-1]["case_id"] = case["case_id"]


def main_blocks(register, decisions, journal):
    source = register.source
    stop = source.index("## 卷七")
    figures = list(FIGURE.finditer(source, 0, stop))
    assert len(figures) == 64
    start = figures[0].start()
    register.row([(0, start)], "layout", "excluded", reason="Титул, оглавление и шапка первого тома.")
    for number, figure in enumerate(figures, 1):
        end = figures[number].start() if number < 64 else stop
        tail = re.search(r"(?m)^周易卷第", source[figure.end():end])
        content_end = figure.end() + tail.start() if tail else end
        if tail:
            register.row([(content_end, end)], "layout", "excluded", reason="Колофон и шапка следующего тома.")
        register.row([(figure.start(), figure.end())], "structural", "excluded",
                     reason="Знак и подпись триграмм учтены в справочнике.")
        body, offsets = plain(source, figure.end(), content_end)
        bits = register.figures[number - 1]["lines_bottom_up"]
        starts = [(figure.end(), "jing", 0)]
        starts += [(offsets[at], layer, position) for at, layer, position in markers(body, bits, number)]
        all_lemmas = defaultdict(list)
        by_key = defaultdict(list)
        for (start, layer, position), (end, _, _) in zip(starts, starts[1:] + [(content_end, "", 0)]):
            notes = [(m.start(), m.end()) for m in NOTE.finditer(source, start, end)]
            cursor = start
            lemmata = []
            for a, b in notes + [(end, end)]:
                if compact(source[cursor:a]):
                    lemmata.append((cursor, a))
                if a < b:
                    case = decisions.get(str(a))
                    if case and case.get("exclude"):
                        register.row([(a, b)], "editorial", "excluded", reason=case["exclude"])
                    elif case and "case_id" in case:
                        resolution = next(c for c in journal["cases"] if c["case_id"] == case["case_id"])
                        apply_note_case(register, resolution, (a, b), number, layer, position)
                    elif case and "existing" in case:
                        by_key[case["existing"]["id"]].append((a, b))
                    elif case and "target" in case:
                        by_key[tuple(case["target"])].append((a, b))
                    else:
                        by_key[(layer, position)].append((a, b))
                cursor = b
            all_lemmas[layer, position].extend(lemmata)
        for (layer, position), lemmata in all_lemmas.items():
            if lemmata:
                register.include(lemmata, number, layer, position, variant="lemma")
        for key, spans in by_key.items():
            if isinstance(key, str):
                old = decisions[str(spans[0][0])]["existing"]
                register.include(spans, number, old["layer"], old.get("line", 7 if "special" in old else 0),
                                 commentary=True, existing=old)
            else:
                register.include(spans, number, *key, commentary=True)
    return stop


def han_blocks(register, start, decisions, journal):
    source = register.source
    bounds = [start, *(source.index(f"## 卷{volume}") for volume in "八九"),
              source.index("周易序卦第十"), source.index("周易雜卦第十一"),
              source.index("## 略例序"), source.index("## 略例卷十"), len(source)]
    for (begin, end), layer in zip(zip(bounds, bounds[1:]), ("xici-shang", "xici-xia")):
        notes = {match.start(): (match.start(), match.end()) for match in NOTE.finditer(source, begin, end)}
        first_row = len(register.rows)
        for item in decisions["han"][layer]:
            spans = [notes[offset] for offset in item["offsets"]]
            register.include(spans, item["target"][0], layer, item["target"][1], han=True,
                             commentary=True, variant=f"l{register.line(spans[0][0])}",
                             related=item.get("related_keys", ()))
        for item in decisions["passages"]:
            spans = item["offsets"]
            if not begin <= spans[0][0] < end:
                continue
            number, position = item["target"]
            register.include(spans, number, layer, position, variant=f"lemma-l{register.line(spans[0][0])}",
                             related=item.get("related_keys", ()))
        for case in journal["cases"]:
            if case["case_id"] not in {"wang-bi-xici-3289-scope", "wang-bi-xici-3545-stalk-count"}:
                continue
            start_line = case["locator"][0]["ranges"][0][0]
            candidate = source.find(case["original_text"], register.starts[start_line - 1], end)
            if begin <= candidate < end:
                register.row([(candidate, candidate + len(case["original_text"]))], "reference", "excluded",
                             case_id=case["case_id"], reason=case["decision"]["reason"])
        for item in decisions["reference_notes"]:
            offsets = item["offsets"]
            if begin <= offsets[0] < end:
                register.row([notes[offset] for offset in offsets], "reference", "excluded", reason=item["reason"])
        for item in decisions["cases"]:
            spans = item["offsets"]
            if not begin <= spans[0][0] < end:
                continue
            case = next(c for c in journal["cases"] if c["case_id"] == item["case_id"])
            status = case["decision"]["status"]
            if case["locator"] != register.locator(spans) or case["original_text"] != source[slice(*spans[0])]:
                raise ValueError(f'Source evidence changed for {case["case_id"]}')
            if status == "approved":
                number, position = item["options"][case["decision"]["selected_option"]]
                register.include(spans, number, layer, position, variant=f"lemma-l{register.line(spans[0][0])}")
                register.rows[-1]["case_id"] = case["case_id"]
            elif status == "excluded":
                register.row(spans, "reference", "excluded", case_id=case["case_id"],
                             reason=case["decision"]["reason"])
            else:
                register.row(spans, "reference", "pending", case_id=case["case_id"])
        claimed = sorted((a, b) for r in register.rows[first_row:] for a, b in r["offsets"])
        cursor = begin
        for left, right in [*claimed, (end, end)]:
            assert cursor <= left, (register.line(cursor), register.line(left))
            if cursor < left:
                register.row([(cursor, left)], "reference", "excluded",
                             reason="Служебное оформление или справочный материал вне отобранных пассажей.")
            cursor = right
    register.row([(bounds[2], bounds[3])], "說卦", "excluded",
                 reason="Описывает триграммы и общие правила. Справочный раздел.")
    for (begin, end), layer in zip(zip(bounds[3:], bounds[4:]), ("xugua", "zagua")):
        first_row = len(register.rows)
        for item in decisions["appendices"][layer]:
            commentary = item.get("commentary", False)
            start = item["offsets"][0][0]
            line = register.line(start)
            column = start - register.starts[line - 1] + 1
            register.include(item["offsets"], item["target"][0], layer, 0,
                             commentary=commentary, han=commentary,
                             variant=f'{"note" if commentary else "lemma"}-l{line}-c{column}',
                             related=item.get("related_keys", ()))
        for item in decisions.get("appendix_cases", ()):
            if item["layer"] != layer:
                continue
            spans = item["offsets"]
            case = next(c for c in journal["cases"] if c["case_id"] == item["case_id"])
            if case["locator"] != register.locator(spans) or case["original_text"] != source[slice(*spans[0])]:
                raise ValueError(f'Source evidence changed for {case["case_id"]}')
            status = case["decision"]["status"]
            if status == "approved":
                commentary = item.get("commentary", False)
                register.include(spans, item["options"][case["decision"]["selected_option"]], layer, 0,
                                 variant=f'case-l{register.line(spans[0][0])}', commentary=commentary, han=commentary,
                                 related=item.get("related_keys", ()))
            else:
                register.row(spans, "reference", status, reason=case["decision"]["reason"])
            register.rows[-1]["case_id"] = case["case_id"]
        claimed = sorted((a, b) for row in register.rows[first_row:] for a, b in row["offsets"])
        cursor = begin
        for left, right in [*claimed, (end, end)]:
            assert cursor <= left, (layer, register.line(cursor), register.line(left))
            if cursor < left:
                register.row([(cursor, left)], "reference", "excluded",
                             reason="Служебное оформление, общая помета или переход без самостоятельного толкования фигуры.")
            cursor = right
    register.row([(bounds[5], bounds[6])], "略例序", "excluded", reason="Справочное предисловие.")
    register.row([(bounds[6], bounds[7])], "略例卷十", "excluded",
                 reason="Самостоятельное сочинение и пометы Син Шу. Справочный раздел.")


def assemble(index, journal):
    validate_journal(journal, "public")
    register = Register(read_source(), load("sources/wang-bi-han-kangbo/pages.json"), index["hexagrams"])
    register.load_corrections(CORRECTIONS_FILE, SOURCE_SHA)
    decisions = load(ANNOTATIONS)
    appendices = main_blocks(register, decisions["notes"], journal)
    han_blocks(register, appendices, decisions, journal)
    register.finish()
    register.check_applied_corrections()
    return register


def artifacts(register, index):
    records = [record for record, _ in register.entries.values()]
    qian = {record["id"] for record in index["records"]
            if record["source_id"] == "wang-bi" and record["hexagram"] == 1
            and record["id"].startswith("wang-bi:") and record["layer"] not in {"xici-shang", "xici-xia"}}
    assert qian <= register.entries.keys(), qian - register.entries.keys()
    supplement = (ROOT / SUPPLEMENT_PATH).read_bytes()
    if sha256(supplement).hexdigest() != SUPPLEMENT_SHA:
        raise ValueError(f"The preserved edition excerpt changed: {SUPPLEMENT_PATH}")
    excerpt = "渙者乘理以散動也"
    assert excerpt + "刳口孤反" in supplement.decode("utf8").splitlines()[7]
    supplemental = {
        "id": "han-kangbo-siku:xici-xia:59:hexagram", "key": "59:hexagram", "hexagram": 59,
        "source_id": SUPPLEMENT_ID, "author": AUTHOR, "material": "commentary", "layer": "xici-xia",
        "kind": "hexagram", "anchor": "han-kangbo-siku-xici-xia-59-hexagram", "file": "hexagrams/59/han-kangbo-siku.md",
        "locator": [dict(path=SUPPLEMENT_PATH, ranges=[[8, 8]], section="卷八 / 繫辭下", source_urls=[SUPPLEMENT_URL],
                         printed_pages=[])],
    }
    index["records"] = replace_source_records(index["records"], {"wang-bi", SUPPLEMENT_ID}, records + [supplemental])
    index["source_files"][SOURCE] = SOURCE_SHA
    index["source_files"][SUPPLEMENT_PATH] = SUPPLEMENT_SHA
    index["sources"][SUPPLEMENT_ID] = dict(
        title="周易註（四庫全書本）", author=AUTHOR, language="zh-Hant", path=SUPPLEMENT_PATH, url=SUPPLEMENT_URL,
        edition="四庫全書本, 卷八, 繫辭下, Wikisource oldid=9741375",
        rights="Исторический текст — общественное достояние. Электронная транскрипция Wikisource — CC BY-SA 4.0.",
    )
    source = index["sources"]["wang-bi"]
    source["edition"] = "四部叢刊本, факсимиле сунского издания, 卷一–卷九"
    outputs = {"knowledge/index.json": dump(index)}
    volumes = [{"section": title, "lines": [register.line(a), register.line(b - 1)]}
               for (a, title), (b, _) in zip(register.volumes, register.volumes[1:] + [(len(register.source), "")])]
    outputs[REGISTRY] = dump({
        "source_id": "wang-bi", "source_sha256": SOURCE_SHA, "source_lines": len(register.source.splitlines()),
        "coordinates": "Смещения кодовых точек с нуля, полуоткрытые, после приведения CRLF к LF.",
        "volumes": volumes, "counts": dict(Counter(row["status"] for row in register.rows)),
        "structural_corrections": [
            {"number": number, "reported_symbol": CORRECTIONS[number][0],
             "confirmed_symbol": CORRECTIONS[number][1], "facsimile": CORRECTIONS[number][3]}
            for number in (48, 62)
        ],
        "fragments": sorted(register.rows, key=lambda row: row["offsets"][0][0]),
        "parallel_supplement": {"source_id": SUPPLEMENT_ID, "locator": supplemental["locator"],
                                "chunk_ids": [supplemental["id"]],
                                "transformation": "Из скобок выделена авторская глосса перед фонетической пометой."},
    })
    files = defaultdict(list)
    for record, body in register.entries.values():
        files[record["file"]].append(f'<a id="{record["anchor"]}"></a>\n\n'
                                    f'## {record["key"]} · {record["layer"]}\n\n{body}')
    for file, blocks in files.items():
        path = f"knowledge/{file}"
        number = int(file.split("/")[1])
        figure = register.figures[number - 1]
        header = f'# {number:02} · {figure["name_zh"]} {figure["symbol"]} · 四部叢刊本\n\n'
        header += "Ревизии в локаторах индекса. Электронная редакция Wikisource — [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). "
        header += "[Локальный исходник](../../../sources/wang-bi-han-kangbo/text.md).\n\n"
        outputs[path] = header + "\n\n".join(blocks) + "\n"
    outputs["knowledge/" + supplemental["file"]] = (
        f'# 59 · 渙 ䷺ · Хань Канбо\n\n[周易註, 卷八]({SUPPLEMENT_URL}) · '
        f'[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)\n\n'
        f'<a id="{supplemental["anchor"]}"></a>\n\n## 59:hexagram · xici-xia\n\n{excerpt}\n'
    )
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    index, journal = load("knowledge/index.json"), load(REVIEW)
    register = assemble(index, journal)
    for path, data in artifacts(register, index).items():
        local = ROOT / path
        if args.check:
            assert local.read_text(encoding="utf-8") == data, path
        else:
            local.parent.mkdir(exist_ok=True, parents=True)
            local.write_text(data, encoding="utf-8", newline="\n")
    print(len(register.entries), "chunks,", len(register.rows), dict(Counter(r["status"] for r in register.rows)))


if __name__ == "__main__":
    main()
