"""Build the Zhouyi corpus and reconcile it with the unchanged Wikisource export."""

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
SOURCE = "sources/zhou-yi/text.md"
NAMES = "Творчество|Исполнение|Начальная трудность|Недоразвитость|Необходимость ждать|Суд (Тяжба)|Войско|Приближение|Воспитание малым|Наступление (Поступь)|Расцвет|Упадок|Единомышленники (Родня)|Обладание великим (Владение многими)|Смирение|Вольность|Последование|[Исправление] порчи|Посещение|Созерцание|Стиснутые зубы|Убранство|Разрушение (Разорение)|Возврат|Беспорочность|Воспитание великим|Питание|Переразвитие великого|(Повторная) опасность ((Двойная) бездна)|Сияние|Взаимодействие (Сочетание)|Постоянство|Бегство|Мощь великого (Великая мощь)|Восход|Поражение света|Домашние|Разлад|Препятствие|Разрешение|Убыль|Приумножение|Выход|Перечение|Воссоединение|Подъем|Истощение|Колодец|Смена|Жертвенник|Возбуждение (Молния)|Сосредоточенность (Хребет)|Течение|Невеста|Изобилие|Странствие|Проникновение|Радость|Раздробление|Ограничение|Внутренняя правда|Переразвитие малого|Уже конец|Еще не конец".split("|")
SOURCE_SHA = "734c0d3da68ea059eb0dcc072831927531dfed9565dbd12f55740932f9a69293"
HEADING = re.compile(r"## (\d+)\. (\S+)")
LIST = re.compile(r"\s*(?:(\d+)\. |[+\-:] +)")
LINK = re.compile(r'\[([^\[\]]+)\]\(https?://[^\s)]+(?: "[^"]*")?\)')
LAYERS = {"易經": "jing", "彖": "tuan", "象": "da-xiang", "文言": "wenyan"}
TRIGRAMS = dict(zip("☰☱☲☳☴☵☶☷", zip("乾兌離震巽坎艮坤", ("111","110","101","100","011","010","001","000"))))
CORRECTIONS = {
    39: ("䷷", "䷦", "001010", "https://zh.wikisource.org/wiki/Page:文淵閣四庫全書_0012冊.djvu/656"),
    48: ("䷦", "䷯", "011010", "https://zh.wikisource.org/wiki/Page:Sibu_Congkan0001-王弼-周易-2-1.djvu/127"),
    62: ("䷋", "䷽", "001100", "https://zh.wikisource.org/wiki/Page:Sibu_Congkan0002-王弼-周易-2-2.djvu/17"),
}


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


URI_SAFE = ":/?#[]@!$&'()*+,;=-._~%"


def encode_source_url(url):
    return quote(url, safe=URI_SAFE)


def validate_source_url(url):
    if encode_source_url(url) != url or re.search(r"%(?![0-9a-fA-F]{2})", url):
        raise ValueError(f"Invalid source URI: {url}")
    parts = urlsplit(url)
    if parts.scheme not in {"https", "http"} or not parts.hostname or parts.netloc.count("@") > 1:
        raise ValueError(f"Invalid source URI: {url}")
    _ = parts.port


def encode_locators(value):
    if isinstance(value, dict):
        return {key: [encode_source_url(url) for url in item] if key == "source_urls"
                else encode_locators(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [encode_locators(item) for item in value]
    return value


def dump(document):
    return json.dumps(encode_locators(document), ensure_ascii=False, indent=2) + "\n"


def validate_journal(journal, access):
    if journal.get("access") != access or not isinstance(journal.get("cases"), list):
        raise ValueError(f"Invalid {access} journal")
    seen = set()
    for case in journal["cases"]:
        identity = case["case_id"]
        locator = case["locator"]
        if identity in seen or not isinstance(locator, list) or not locator:
            raise ValueError(f"Invalid or duplicate case: {identity}")
        seen.add(identity)
        for item in locator:
            if (not isinstance(item, dict)
                or not {"path", "ranges", "source_urls", "printed_pages"} <= item.keys()
                or item.keys() - {"path", "ranges", "source_urls", "printed_pages", "section", "anchor"}
                or not item["path"] or not isinstance(item["ranges"], list) or not item["ranges"]
                or any(not isinstance(span, list) or len(span) != 2 or
                       any(type(n) is not int for n in span) or not 1 <= span[0] <= span[1]
                       for span in item["ranges"])
                or not isinstance(item["source_urls"], list)
                or any(not isinstance(url, str) or not url.startswith(("https://", "http://"))
                       for url in item["source_urls"])
                or len(set(item["source_urls"])) != len(item["source_urls"])
                or not isinstance(item["printed_pages"], list)
                or any(not isinstance(page, dict) or set(page) != {"start", "end"} or
                       any(not isinstance(value, str) or not value for value in page.values())
                       for page in item["printed_pages"])
                or any(not isinstance(item[field], str) or not item[field].strip()
                       for field in ("path", "section", "anchor") if field in item)):
                raise ValueError(f"Invalid locator: {identity}")
        options = [option["id"] for option in case["options"]]
        decision = case["decision"]
        status = decision["status"]
        if status not in {"pending", "approved", "excluded"} or not decision["reason"].strip():
            raise ValueError(f"Invalid decision: {identity}")
        if status == "pending":
            if decision["selected_option"] is not None:
                raise ValueError(f"Pending case has a selected option: {identity}")
        elif (decision["selected_option"] not in options or not decision["author"].strip()
              or date.fromisoformat(decision["date"]).isoformat() != decision["date"]):
            raise ValueError(f"Incomplete decision: {identity}")


def values(bits):
    return list(map(int, bits))


def trigram(symbol):
    name, bits = TRIGRAMS[symbol]
    return {"name_zh": name, "symbol": symbol, "lines_bottom_up": values(bits)}


def catalog(lines):
    start = lines.index("## 六十四卦速查表")
    columns = re.findall("[☰-☷]", lines[start + 2])
    figures = {}
    for row in lines[start + 4:start + 12]:
        lower = trigram(re.search("[☰-☷]", row)[0])
        cells = re.findall(r"([䷀-䷿]) \[([^\]]+)\]", row)
        assert len(cells) == len(columns) == 8
        for (symbol, name), upper_symbol in zip(cells, columns):
            number = ord(symbol) - ord("䷀") + 1
            upper = trigram(upper_symbol)
            figures[number] = {
                "number": number, "name_ru": NAMES[number - 1], "name_zh": name,
                "symbol": symbol, "lines_bottom_up": lower["lines_bottom_up"] + upper["lines_bottom_up"],
                "lower_trigram": lower, "upper_trigram": upper,
                "structural_source": SOURCE + "#六十四卦速查表",
            }
    assert sorted(figures) == list(range(1, 65))
    assert len({tuple(entry["lines_bottom_up"]) for entry in figures.values()}) == 64
    for number, (_, symbol, bits, _) in CORRECTIONS.items():
        assert (figures[number]["symbol"], figures[number]["lines_bottom_up"]) == (symbol, values(bits))
    return [figures[number] for number in sorted(figures)]


def target(number, position=0, general="judgment"):
    kind = general if position == 0 else "line" if position < 7 else "special"
    extra = {}
    if kind == "line":
        extra["line"] = position
    if kind == "special":
        extra["special"] = {1: "yong9", 2: "yong6"}[number]
    suffix = ":" + str(next(iter(extra.values()))) if extra else ""
    return f"{number:02}:{kind}{suffix}", kind, extra


def grouped(numbers):
    ranges = []
    for number in sorted(set(numbers)):
        if ranges and ranges[-1][1] == number - 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ranges


class Corpus:
    def __init__(self, lines, pages, figures, journal):
        self.lines = lines
        self.pages = pages
        self.figures = figures
        self.rows = []
        self.claims = defaultdict(list)
        self.entries = {}
        self.cases = []
        self.saved_cases = {case["case_id"]: case for case in journal["cases"]
                            if case["source_id"] == "zhouyi"}
        self.sections = {}

    def locator(self, section, ranges):
        return {"path": SOURCE, "ranges": ranges, "section": section,
                "source_urls": [encode_source_url(self.pages[self.sections[section]]["revision"])], "printed_pages": []}

    def add_row(self, section, material, spans, status, **result):
        first, start, _ = spans[0]
        fragment = f"zhouyi-L{first:04d}-{start}"
        for number, left, right in spans:
            assert 0 <= left <= right <= len(self.lines[number]), (number, left, right)
            self.claims[number].append((left, right))
        self.rows.append({"fragment_id": fragment, "locator": self.locator(section, grouped(n for n, _, _ in spans)),
                          "material": material, "status": status, **result})
        if any(start or end != len(self.lines[n]) for n, start, end in spans):
            self.rows[-1]["spans"] = spans

    def full(self, numbers):
        return [(n, 0, len(self.lines[n])) for n in numbers]

    def omit(self, section, numbers, reason, material="reference"):
        if numbers:
            self.add_row(section, material, self.full(numbers), "excluded", reason=reason)

    def text(self, span, transform):
        number, left, right = span
        raw = self.lines[number][left:right]
        if transform == "verbatim":
            return raw
        body = LIST.sub("", raw, count=1)
        if transform == "judgment":
            body = re.sub(r"^\*\*[^*]+\*\*[：:]\s*", "", body)
        if transform == "da-heading":
            body = re.sub(r"^[^：]+：", "", body, count=1)
        if transform == "wiki-link-label":
            body = LINK.sub(lambda match: match[1].removeprefix("周易/"), body)
        return LINK.sub(r"\1", body).replace("**", "")

    def include(self, section, layer, number, position, spans, *, general="judgment",
                variant="", related=(), transform="markdown", author=None):
        key, kind, extra = target(number, position, general)
        identity = f"zhouyi:{layer}:{key}" + (f":{variant}" if variant else "")
        anchor = identity.replace(":", "-")
        filename = f"hexagrams/{number:02}/zhouyi.md"
        material = "original" if layer == "jing" else "commentary"
        record = {"id": identity, "key": key, "hexagram": number, "source_id": "zhouyi",
                  "material": material, "layer": layer, "kind": kind, "anchor": anchor,
                  "locator": [self.locator(section, [[start, end]]) for start, end in grouped(n for n, _, _ in spans)],
                  **extra, "file": filename}
        if author:
            record["author"] = author
        if related:
            record["related_keys"] = list(related)
        body = "\n\n".join(self.text(span, transform) for span in spans)
        assert identity not in self.entries and body.strip(), identity
        self.entries[identity] = (record, body)
        self.add_row(section, layer, spans, "included", chunk_ids=[identity], transformation=transform)
        return identity

    def pending(self, section, layer, spans, reason, options, inclusion=None):
        case = f"zhouyi-{layer}-{spans[0][0]}-{spans[0][1]}"
        current = {"case_id": case, "source_id": "zhouyi",
                           "locator": [self.locator(section, grouped(n for n, _, _ in spans))],
                           "original_text": "\n".join(self.text(span, "verbatim") for span in spans),
                           "reason": reason,
                           "options": [{"id": name, "classification": label, "evidence": evidence}
                                       for name, label, evidence in options],
                           "decision": {"status": "pending", "selected_option": None,
                                        "reason": "Требуется согласование границы или структурной привязки."}}
        saved = self.saved_cases.pop(case, None)
        if saved is not None:
            if any(saved[field] != current[field] for field in ("locator", "original_text")):
                raise ValueError(f"Evidence changed for {case}; review the saved decision explicitly")
            current = saved
        self.cases.append(current)
        decision = current["decision"]
        if decision["status"] == "approved":
            if inclusion is None or decision["selected_option"] != inclusion["option"]:
                raise ValueError(f"No matching inclusion mapping for approved case {case}")
            self.include(section, layer, *inclusion["target"], spans, **{
                key: value for key, value in inclusion.items() if key not in {"option", "target"}
            })
            self.rows[-1]["case_id"] = case
        elif decision["status"] == "excluded":
            self.add_row(section, layer, spans, "excluded", case_id=case, reason=decision["reason"])
        else:
            self.add_row(section, layer, spans, "pending", case_id=case)

    def primary(self, start, end, number, name):
        section = f"{number}. {name}"
        self.sections[section] = number
        groups = defaultdict(list)
        layer = None
        position = 0
        markup = []
        for n in range(start, end):
            line = self.lines[n]
            label = re.fullmatch(r"\* \*\*(易經|彖|象|文言)曰?：\*\*", line)
            item = LIST.match(line)
            if label:
                layer = LAYERS[label[1]]
                position = 0
            if not (layer and item):
                assert label or not line or n < start + 10, (n, line)
                markup.append(n)
                continue
            if item[1]:
                position = int(item[1])
            elif line.startswith("  + "):
                position = 0
            part = "xiao-xiang" if layer == "da-xiang" and position else layer
            groups[part, position].append(n)
        self.omit(section, markup, "Заголовок, навигация, знаки гексаграммы, названия слоёв и пустые строки.", "markup")
        expected = set(range(7 + (number in (1, 2))))
        assert {p for layer, p in groups if layer == "jing"} == expected
        assert {p for layer, p in groups if layer == "xiao-xiang"} == expected - {0}
        for (layer, position), numbers in groups.items():
            transform = "judgment" if layer == "jing" and position == 0 and number != 29 else "markdown"
            self.include(section, layer, number, position, self.full(numbers),
                         general="hexagram" if layer == "da-xiang" else "judgment", transform=transform)

    def wing(self, section, layer, number, position, numbers, review, *, general="judgment",
             transform="markdown", spans=None):
        key = target(number, position, general)[0]
        base_id = f"zhouyi:{layer}:{key}"
        spans = spans or self.full(numbers)
        decision = review[f"{layer}/{key}"]
        if decision["status"] == "duplicate":
            self.add_row(section, layer, spans, "excluded", reason=decision["reason"],
                         equivalent_chunk_id=base_id)
        elif decision["status"] == "pending":
            self.pending(section, layer, spans, decision["reason"],
                         [["variant", f"Самостоятельное разночтение под {key}", "В электронной редакции зафиксировано отдельное чтение."],
                          ["duplicate", "Параллельный или дефектный текст", f"Сопоставить со свидетельством {base_id}."]],
                         {"option": "variant", "target": (number, position), "general": general,
                          "transform": transform, "variant": "standalone"})
        else:
            assert decision["status"] == "include"
            self.include(section, layer, number, position, spans, general=general,
                         variant="standalone", transform=transform)

    def cover(self):
        for number in range(1, len(self.lines)):
            spans = sorted(self.claims[number])
            assert spans, ("unaccounted line", number)
            cursor = 0
            for start, end in spans:
                assert cursor == start, ("gap or overlap", number, spans)
                cursor = end
            assert cursor == len(self.lines[number]), (number, cursor)


def standalone(corpus, decisions):
    corpus.sections.update({"彖": 65, "大象": 66, "小象": 67, "文言": 68})
    review = decisions["standalone"]
    for number in range(1, 65):
        corpus.wing("彖", "tuan", number, 0, [2207 + 4 * (number - 1)], review)
        corpus.wing("大象", "da-xiang", number, 0, [2466 + number], review,
                    general="hexagram", transform="da-heading")
    number = position = 0
    for n in range(2533, 3118):
        line = corpus.lines[n]
        if line.startswith("### ") or n == 2858:
            number += 1
            position = 0
        elif re.match(r"\d+\. ", line) or n in (2679, 2733, 2820):
            position += 1
            if n == 2869:
                split = line.index("六二《象》")
                corpus.wing("小象", "xiao-xiang", number, position, [], review, spans=[(n, 0, split)])
                position += 1
                corpus.wing("小象", "xiao-xiang", number, position, [], review, spans=[(n, split, len(line))])
            else:
                corpus.wing("小象", "xiao-xiang", number, position, [n], review)
    assert (number, position) == (64, 6)
    qian = {
        0: [3126, 3128, 3129, 3130, 3172, 3174, 3176],
        1: [3132, 3134, 3156, 3164, 3177, 3179],
        2: [3136, 3138, 3157, 3165, 3180],
        3: [3140, 3142, 3158, 3166, 3181],
        4: [3144, 3146, 3159, 3167, 3182],
        5: [3148, 3150, 3160, 3168, 3183],
        6: [3152, 3154, 3161, 3169, 3184, 3185],
        7: [3162, 3170],
    }
    kun = {0: [3223, 3225], 1: [3226, 3227, 3228], 2: [3230], 3: [3231],
           4: [3232], 5: [3233], 6: [3234, 3235]}
    for number, groups in enumerate((qian, kun), 1):
        for position, numbers in groups.items():
            key = target(number, position)[0]
            remaining = set(numbers)
            for item in decisions["wenyan"][key]:
                subset = item["lines"]
                remaining.difference_update(subset)
                if item["status"] == "duplicate":
                    corpus.add_row("文言", "wenyan", corpus.full(subset), "excluded", reason=item["reason"],
                                   equivalent_chunk_id=f"zhouyi:wenyan:{key}")
                elif item["status"] == "pending":
                    corpus.pending("文言", "wenyan", corpus.full(subset), item["reason"],
                                   [["variant", f"Самостоятельное чтение под {key}", "Пунктуация или графика меняет возможный разбор."],
                                    ["duplicate", "Редакционное оформление того же текста", "Сопоставить с основным блоком 文言."]],
                                   {"option": "variant", "target": (number, position), "variant": f"l{subset[0]}"})
                else:
                    assert item["status"] == "include"
                    corpus.include("文言", "wenyan", number, position, corpus.full(subset),
                                   variant=f"l{subset[0]}")
            assert not remaining, (key, remaining)


def semantic_passages(corpus, decisions):
    corpus.sections.update({"繫辭上": 69, "繫辭下": 70, "說卦": 71, "序卦": 72, "雜卦": 73})
    for item in decisions["semantic_passages"]:
        section, layer = item["section"], item["layer"]
        spans = []
        for ref in item["source"]:
            if isinstance(ref, int):
                spans.extend(corpus.full([ref]))
            else:
                spans.append(tuple(ref))
        if "pending" in item:
            corpus.pending(section, layer, spans, item["pending"], item["options"], item.get("inclusion"))
        elif "exclude" in item:
            corpus.add_row(section, layer, spans, "excluded", reason=item["exclude"])
        else:
            number, position = item["target"]
            general = item.get("kind", "hexagram")
            corpus.include(section, layer, number, position, spans, general=general,
                           related=item.get("related_keys", ()), variant=f"l{spans[0][0]}",
                           author=item.get("author"))


def remainder(corpus, start, end, section):
    """Account for every remaining line, preserving whole excluded sections."""
    pending = []
    reason = None
    for n in range(start, end):
        if corpus.claims[n]:
            corpus.omit(section, pending, reason)
            pending = []
            cursor = 0
            for left, right in sorted(corpus.claims[n]) + [(len(corpus.lines[n]), len(corpus.lines[n]))]:
                assert left >= cursor, (n, left, cursor)
                if left > cursor:
                    raw = corpus.lines[n][cursor:left]
                    explanation = ("Служебное оформление." if not LIST.sub("", raw, count=1).strip()
                                   else "Вводное повествование без объяснения отдельной фигуры или черты.")
                    corpus.add_row(section, "reference", [(n, cursor, left)], "excluded", reason=explanation)
                cursor = right
            continue
        line = corpus.lines[n]
        if not line or line.startswith(("#", "|", "[Wikisource]")) or line == "'":
            classification = "Служебное оформление, навигация и пустые строки."
        else:
            classification = "Справочный пассаж без законченного объяснения конкретной гексаграммы, черты или изречения."
        if reason != classification:
            corpus.omit(section, pending, reason)
            reason = classification
            pending = []
        pending.append(n)
    corpus.omit(section, pending, reason)


def assemble(journal=None):
    if journal is None:
        journal = load("docs/chunking_review.json")
    validate_journal(journal, "public")
    source = (ROOT / SOURCE).read_bytes()
    assert sha256(source).hexdigest() == SOURCE_SHA, "Разметка относится к конкретной редакции исходника"
    lines = ["", *source.decode("utf-8").splitlines()]
    figures = catalog(lines)
    corpus = Corpus(lines, load("sources/zhou-yi/pages.json"), figures, journal)
    decisions = load("scripts/zhouyi_decisions.json")
    headings = [(n, int(match[1]), match[2]) for n, line in enumerate(lines) if (match := HEADING.fullmatch(line))]
    assert len(headings) == 64
    for (start, number, name), (end, _, _) in zip(headings, headings[1:] + [(2201, 0, "")]):
        assert name == figures[number - 1]["name_zh"]
        corpus.primary(start, end, number, name)
    corpus.sections["Вводные и справочные таблицы"] = 0
    for start, end in ((1, 40), (40, 53), (53, 149), (149, headings[0][0])):
        corpus.omit("Вводные и справочные таблицы", range(start, end),
                    "Введение, навигация или справочная таблица. 六十四卦速查表 использована для обоих индексов.")
    standalone(corpus, decisions)
    semantic_passages(corpus, decisions)
    corpus.omit("說卦", range(3434, 3546),
                "Справочный раздел о восьми триграммах. Совпадающие имена не обозначают гексаграммы.")
    for section, start, end in (("文言", 3187, 3221), ("文言", 3237, 3254), ("雜卦", 3673, len(lines))):
        corpus.omit(section, range(start, end), "Отдельный справочный раздел 校詁版.")
    for section, start, end in (
        ("彖", 2201, 2461), ("大象", 2461, 2532), ("小象", 2532, 3118), ("文言", 3118, 3254),
        ("繫辭上", 3254, 3342), ("繫辭下", 3342, 3434), ("說卦", 3434, 3546),
        ("序卦", 3546, 3627), ("雜卦", 3627, len(lines)),
    ):
        remainder(corpus, start, end, section)
    corpus.cover()
    if corpus.saved_cases:
        raise ValueError(f"Stored cases missing from source annotation: {sorted(corpus.saved_cases)}")
    return corpus


def artifacts(corpus, public, private, journal):
    records = [record for record, _ in corpus.entries.values()]
    excluded_ids = {case["former_chunk_id"] for case in journal["cases"]
                    if "former_chunk_id" in case and case["decision"]["status"] == "excluded"}
    others = [record for record in public["records"]
              if record["source_id"] != "zhouyi" and record["id"] not in excluded_ids]
    new_ids = {record["id"] for record in records}
    old_ids = {
        record["id"] for record in public["records"]
        if record["source_id"] == "zhouyi" and record["hexagram"] == 1
        and record["layer"] in (set(LAYERS.values()) | {"xiao-xiang"})
        and len(record["id"].split(":")) == len(record["key"].split(":")) + 2
    }
    assert old_ids <= new_ids, old_ids - new_ids
    public["records"] = records + others
    public["hexagrams"] = private["hexagrams"] = corpus.figures
    source = public["sources"]["zhouyi"]
    source.update(edition="Китайская Wikisource; ревизии 74 страниц указаны в локаторах",
                  url=corpus.pages[0]["revision"])
    public["source_files"][SOURCE] = SOURCE_SHA
    journal["cases"] = [case for case in journal["cases"] if case["source_id"] != "zhouyi"] + corpus.cases
    registry = {"source_id": "zhouyi", "source_sha256": SOURCE_SHA, "source_lines": len(corpus.lines) - 1,
                "coordinate_convention": "Строки: с 1, включительно. spans: [строка, начало с 0, конец исключительно], Unicode.",
                "counts": dict(Counter(row["status"] for row in corpus.rows)),
                "structural_corrections": [
                    {"number": number, "reported_symbol": old, "confirmed_symbol": confirmed,
                     "lines_bottom_up": values(bits), "facsimile": url}
                    for number, (old, confirmed, bits, url) in CORRECTIONS.items()
                ],
                "fragments": sorted(corpus.rows, key=lambda row: row["fragment_id"])}
    outputs = {"knowledge/index.json": dump(public), "knowledge_private/index.json": dump(private),
               "docs/chunking_review.json": dump(journal), "docs/chunking/zhouyi-processing.json": dump(registry)}
    comparison_path = "docs/chunking/zhouyi-reconciliation.json"
    comparison = load(comparison_path)
    review_rows = {row["case_id"]: row for row in corpus.rows if "case_id" in row}
    comparison["review_resolution"] = []
    for case in journal["cases"]:
        identity = case["case_id"]
        if case["source_id"] != "zhouyi" and identity not in {
            "wang-bi-xici-3289-scope", "wang-bi-xici-3545-stalk-count",
        }:
            continue
        row = review_rows.get(identity, {})
        result = {"case_id": identity, "decision": case["decision"]}
        for field in ("fragment_id", "chunk_ids"):
            if field in row:
                result[field] = row[field]
        if "former_chunk_id" in case:
            result["former_chunk_id"] = case["former_chunk_id"]
        if "proposal" in case:
            result["proposal"] = case["proposal"]
        comparison["review_resolution"].append(result)
    outputs[comparison_path] = dump(comparison)
    sections = defaultdict(list)
    for record, body in corpus.entries.values():
        titles = {"judgment": "Основное изречение", "hexagram": "Гексаграмма в целом",
                  "line": f"Черта {record.get('line', '')}",
                  "special": "Особое изречение " + ("用九" if record["hexagram"] == 1 else "用六")}
        title = titles[record["kind"]]
        if record["locator"][0]["section"] in ("彖", "大象", "小象", "文言"):
            title += " · Отдельная редакция"
        sections[record["hexagram"]].append(f'<a id="{record["anchor"]}"></a>\n\n'
                                           f'## {title} · {record["layer"]}\n\n{body}')
    for number, blocks in sections.items():
        figure = corpus.figures[number - 1]
        url = corpus.pages[number]["revision"]
        header = f'# {number:02} · {figure["name_zh"]} {figure["symbol"]} · 周易\n\n'
        header += "Древнекитайский канон. Историческое авторство не установлено.\n\n"
        header += f'[{corpus.pages[number]["title"]} в Wikisource]({url}) · '
        header += '[Локальный исходник](../../../sources/zhou-yi/text.md) · '
        header += '[CC BY-SA 4.0 для электронной редакции](https://creativecommons.org/licenses/by-sa/4.0/)\n\n'
        outputs[f"knowledge/hexagrams/{number:02}/zhouyi.md"] = header + "\n\n".join(blocks) + "\n"
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare generated artifacts without writing them")
    args = parser.parse_args()
    validate_journal(load("knowledge_private/chunking_review.json"), "private")
    corpus = assemble()
    outputs = artifacts(corpus, load("knowledge/index.json"), load("knowledge_private/index.json"),
                        load("docs/chunking_review.json"))
    for relative, expected in outputs.items():
        path = ROOT / relative
        if args.check:
            assert path.read_text(encoding="utf-8") == expected, relative
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8", newline="\n")
    print(len(corpus.entries), "chunks,", len(corpus.rows), "source fragments,",
          dict(Counter(row["status"] for row in corpus.rows)))


if __name__ == "__main__":
    main()

