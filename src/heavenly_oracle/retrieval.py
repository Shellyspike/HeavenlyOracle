"""Поиск и извлечение материалов HeavenlyOracle.

Python 3.11. Зависимости только из стандартной библиотеки.

Состав первоначальной выдачи соответствует Q8 и согласованию задачи №16.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class RetrievalError(ValueError):
    """Базовая ошибка поиска и извлечения."""


class InvalidIndex(RetrievalError):
    """Ошибка структуры индекса или корпуса."""


class InvalidQuery(RetrievalError):
    """Некорректный запрос или результат алгоритма."""


class UnknownRecord(InvalidQuery):
    """Запрошен отсутствующий идентификатор."""


class FragmentError(RetrievalError):
    """Ошибка извлечения Markdown-фрагмента."""


KEY_RE = re.compile(
    r"(?P<number>0[1-9]|[1-5][0-9]|6[0-4]):"
    r"(?P<part>judgment|hexagram|book-note|"
    r"line:[1-6]|special:yong[69])"
)

ANCHOR_RE = re.compile(
    r"""^[ \t]*<a[ \t]+id=["']([^"']+)["'][ \t]*>"""
    r"""</a>[ \t]*$""",
    re.MULTILINE,
)

HEADING_RE = re.compile(r"^#{1,6}[ \t]+\S.*$")

REQUIRED_RECORD_FIELDS = frozenset({
    "id",
    "key",
    "hexagram",
    "source_id",
    "material",
    "layer",
    "kind",
    "file",
    "anchor",
    "locator",
})

REQUIRED_INDEX_FIELDS = frozenset({
    "schema_version",
    "access",
    "hexagrams",
    "sources",
    "source_files",
    "records",
})

WING_LAYERS = frozenset({
    "da-xiang",
    "xiao-xiang",
    "tuan",
    "wenyan",
    "xici-shang",
    "xici-xia",
    "xugua",
    "zagua",
})

METADATA_FIELDS = (
    "id",
    "key",
    "hexagram",
    "source_id",
    "material",
    "layer",
    "kind",
    "line",
    "special",
    "scope",
    "related_keys",
    "mapping_note",
)


Q9_FIELDS = ("id", "key", "related_keys", "source_id", "source", "author",
             "material", "layer", "kind", "locator", "text")


def compact_record(item: Mapping[str, Any]) -> dict[str, Any]:
    """Проекция Q9 для основного текста, дозапроса и перечня."""
    return {field: item[field] for field in Q9_FIELDS if field in item}


def _nonempty(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value == value.strip()
        and "\x00" not in value
    )


def _hex_number(value: Any) -> bool:
    return type(value) is int and 1 <= value <= 64


def _validate_key(
    key: Any,
    error: type[RetrievalError] = InvalidQuery,
) -> int | None:
    if not _nonempty(key):
        raise error("Структурный ключ должен быть непустой строкой")

    match = KEY_RE.fullmatch(key)
    if match is None:
        raise error(f"Некорректный структурный ключ: {key!r}")

    number = int(match.group("number"))
    part = match.group("part")

    if part == "special:yong9" and number != 1:
        raise error("yong9 допустим только для гексаграммы №1")

    if part == "special:yong6" and number != 2:
        raise error("yong6 допустим только для гексаграммы №2")

    return number


def _query_values(
    values: Iterable[str] | None,
    name: str,
) -> tuple[str, ...]:
    if values is None:
        return ()

    if isinstance(values, (str, bytes, Mapping, set, frozenset)):
        raise InvalidQuery(f"{name} должен быть упорядоченной коллекцией")

    try:
        result = tuple(values)
    except TypeError as exc:
        raise InvalidQuery(f"Некорректный параметр {name}") from exc

    if any(not _nonempty(value) for value in result):
        raise InvalidQuery(f"Некорректное значение в {name}")

    return result


def _unique(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _normalize_sources(raw: Any) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}

    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, list):
        pairs = []

        for source in raw:
            if not isinstance(source, dict):
                raise InvalidIndex("Некорректное описание источника")

            source_id = source.get("id", source.get("source_id"))
            pairs.append((source_id, source))

        items = pairs
    else:
        raise InvalidIndex("Некорректное поле sources")

    for source_id, source in items:
        if not _nonempty(source_id) or not isinstance(source, dict):
            raise InvalidIndex("Некорректный источник")

        if source_id in result:
            raise InvalidIndex(f"Повтор источника: {source_id}")

        if not _nonempty(source.get("title")):
            raise InvalidIndex(f"Отсутствует название источника: {source_id}")

        author = source.get("author")

        if author is not None and not _nonempty(author):
            raise InvalidIndex(f"Некорректный автор источника: {source_id}")

        result[source_id] = dict(source)

    return result


def _resolve_file(root: Path, value: Any) -> Path:
    if not _nonempty(value):
        raise InvalidIndex("Некорректное поле file")

    relative = Path(value)

    if relative.is_absolute() or ".." in relative.parts:
        raise InvalidIndex("Недопустимый путь к материалу")

    path = (root / relative).resolve()

    if not path.is_relative_to(root):
        raise InvalidIndex("Путь выходит за пределы корпуса")

    return path


def _validate_record(
    record: Any,
    sources: Mapping[str, Any],
) -> None:
    if not isinstance(record, dict):
        raise InvalidIndex("Запись индекса должна быть объектом")

    missing = REQUIRED_RECORD_FIELDS - record.keys()

    if missing:
        raise InvalidIndex(f"Отсутствуют поля записи: {sorted(missing)}")

    for field in (
        "id",
        "source_id",
        "material",
        "layer",
        "kind",
        "anchor",
        "file",
    ):
        if not _nonempty(record[field]):
            raise InvalidIndex(f"Некорректное поле {field}")

    if record["source_id"] not in sources:
        raise InvalidIndex("Неизвестный источник записи")

    if record["material"] not in {
        "original",
        "translation",
        "commentary",
        "interpretation",
    }:
        raise InvalidIndex("Неизвестная категория материала")

    if record["kind"] not in {
        "judgment",
        "line",
        "special",
        "hexagram",
        "book-note",
    }:
        raise InvalidIndex("Неизвестный вид материала")

    number = _validate_key(record["key"], InvalidIndex)
    hexagram = record["hexagram"]

    if number is not None:
        if not _hex_number(hexagram) or hexagram != number:
            raise InvalidIndex("Несогласованные key и hexagram")

        part = record["key"].split(":", 1)[1]
        expected_kind = part.split(":", 1)[0]

        if expected_kind != record["kind"]:
            raise InvalidIndex("Несогласованные key и kind")
    else:
        if (
            record["kind"] != "book-note"
            or (
                hexagram is not None
                and not (type(hexagram) is int and hexagram == 0)
            )
        ):
            raise InvalidIndex("Некорректное общее примечание")

    if "line" in record:
        line = record["line"]

        if (
            record["kind"] != "line"
            or type(line) is not int
            or not 1 <= line <= 6
            or not record["key"].endswith(f":line:{line}")
        ):
            raise InvalidIndex("Несогласованные key и line")

    if "special" in record:
        special = record["special"]

        if (
            record["kind"] != "special"
            or special not in ("yong9", "yong6")
            or not record["key"].endswith(f":special:{special}")
        ):
            raise InvalidIndex("Несогласованные key и special")

    if "author" in record and not _nonempty(record["author"]):
        raise InvalidIndex("Некорректный автор записи")

    related = record.get("related_keys", [])

    if not isinstance(related, list):
        raise InvalidIndex("related_keys должен быть списком")

    for key in related:
        _validate_key(key, InvalidIndex)

    locator = record["locator"]

    if not (
        _nonempty(locator)
        or isinstance(locator, list) and bool(locator)
    ):
        raise InvalidIndex("Некорректный локатор")


def _markdown_fragments(path: Path) -> dict[str, str]:
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise FragmentError("Не удалось прочитать файл материала") from exc

    anchors = list(ANCHOR_RE.finditer(content))
    result: dict[str, str] = {}

    for index, match in enumerate(anchors):
        anchor = match.group(1)

        if anchor in result:
            raise FragmentError("Повторяющийся Markdown-якорь")

        end = (
            anchors[index + 1].start()
            if index + 1 < len(anchors)
            else len(content)
        )

        block = content[match.end():end].strip()
        lines = block.splitlines()

        if not lines or HEADING_RE.fullmatch(lines[0]) is None:
            raise FragmentError("После якоря отсутствует заголовок")

        text = "\n".join(lines[1:]).strip()

        if not text:
            raise FragmentError("Пустой Markdown-фрагмент")

        result[anchor] = text

    return result


@dataclass(frozen=True, slots=True)
class Policy:
    """Политика первоначальной выдачи Q8."""

    originals: frozenset[tuple[str, str]] = frozenset({
        ("zhouyi", "jing"),
        ("wang-bi", "jing"),
        ("zhu-xi", "jing"),
    })

    translations: frozenset[tuple[str, str]] = frozenset({
        ("legge-1882", "jing"),
        ("shchutsky-1993", "third-layer"),
        ("shchutsky-1993", "second-layer"),
    })

    commentaries: frozenset[tuple[str, str]] = frozenset({
        ("zhu-xi", "jing"),
    })

    wing_layers: frozenset[str] = WING_LAYERS

    include_hexagram_wings: bool = True
    wings_for_both_hexagrams: bool = True
    reference_with_commentary: bool = False

    def accepts(
        self,
        record: Mapping[str, Any],
        *,
        reference: bool = False,
        wings_only: bool = False,
    ) -> bool:
        source_layer = (record["source_id"], record["layer"])
        material = record["material"]

        allow_commentary = (
            not reference or self.reference_with_commentary
        )

        if record["layer"] == "da-xiang":
            return wings_only and (
                material in {"original", "translation"}
                or record["source_id"] in {"zhouyi", "zhu-xi"}
                and material == "commentary"
            )

        if wings_only:
            return False

        if record["layer"] in self.wing_layers:
            return allow_commentary and material in {
                "original",
                "translation",
                "commentary",
            }

        if material == "original":
            return source_layer in self.originals

        if material == "translation":
            return source_layer in self.translations

        if material == "commentary":
            return allow_commentary and source_layer in self.commentaries

        return False


DEFAULT_POLICY = Policy()


@dataclass(frozen=True, slots=True)
class Group:
    """Группа материалов выбранного или справочного изречения."""

    key: str
    priority: str | None
    role: str
    ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Plan:
    """Результат поиска без чтения Markdown."""

    groups: tuple[Group, ...]
    initial_ids: tuple[str, ...]
    additional_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Entry:
    record: dict[str, Any]
    path: Path
    access: str
    source: dict[str, Any]
    author: str | None


def _validate_calculation(
    calculation: Mapping[str, Any],
) -> tuple[int, int | None]:
    if not isinstance(calculation, Mapping):
        raise InvalidQuery("Результат алгоритма должен быть объектом")

    required = {
        "method",
        "line_values",
        "primary_hexagram",
        "relating_hexagram",
        "changing_lines",
        "selected_statements",
    }

    if not required <= calculation.keys():
        raise InvalidQuery("Неполный результат алгоритма")

    if not _nonempty(calculation["method"]):
        raise InvalidQuery("Некорректный метод гадания")

    values = calculation["line_values"]

    if (
        not isinstance(values, (list, tuple))
        or len(values) != 6
        or any(type(v) is not int or v not in (6, 7, 8, 9) for v in values)
    ):
        raise InvalidQuery("Некорректные значения черт")

    def get_number(hexagram: Any) -> int:
        if not isinstance(hexagram, Mapping):
            raise InvalidQuery("Некорректная структура гексаграммы")

        fields = {
            "number",
            "name",
            "lines",
            "lower_trigram",
            "upper_trigram",
        }

        if not fields <= hexagram.keys():
            raise InvalidQuery("Неполная структура гексаграммы")

        if not _hex_number(hexagram["number"]):
            raise InvalidQuery("Некорректный номер гексаграммы")

        if not _nonempty(hexagram["name"]):
            raise InvalidQuery("Некорректное название гексаграммы")

        lines = hexagram["lines"]

        if not isinstance(lines, (list, tuple)) or len(lines) != 6:
            raise InvalidQuery("Гексаграмма должна содержать шесть черт")

        if (
            hexagram["lower_trigram"] is None
            or hexagram["upper_trigram"] is None
        ):
            raise InvalidQuery("Не указаны триграммы")

        return hexagram["number"]

    primary = get_number(calculation["primary_hexagram"])
    relating_raw = calculation["relating_hexagram"]

    relating = (
        None if relating_raw is None else get_number(relating_raw)
    )

    changing = calculation["changing_lines"]

    if (
        not isinstance(changing, (list, tuple))
        or any(type(n) is not int or not 1 <= n <= 6 for n in changing)
        or len(set(changing)) != len(changing)
    ):
        raise InvalidQuery("Некорректный перечень изменяющихся черт")

    expected_changes = {
        index
        for index, value in enumerate(values, 1)
        if value in (6, 9)
    }

    if set(changing) != expected_changes:
        raise InvalidQuery("Изменяющиеся черты не соответствуют значениям")

    if bool(changing) != (relating is not None):
        raise InvalidQuery("Несогласованная производная гексаграмма")

    if relating == primary:
        raise InvalidQuery("Производная совпадает с исходной")

    statements = calculation["selected_statements"]

    if not isinstance(statements, (list, tuple)) or not statements:
        raise InvalidQuery("Не указаны выбранные изречения")

    seen: set[str] = set()

    for item in statements:
        if not isinstance(item, Mapping):
            raise InvalidQuery("Некорректное выбранное изречение")

        if "key" not in item or "priority" not in item:
            raise InvalidQuery("Неполное выбранное изречение")

        key = item["key"]
        number = _validate_key(key)

        if (
            number is None
            or number not in (primary, relating)
            or key.endswith((":hexagram", ":book-note"))
        ):
            raise InvalidQuery("Изречение не относится к результату")

        if item["priority"] not in ("main", "secondary", None):
            raise InvalidQuery("Некорректный приоритет")

        if key in seen:
            raise InvalidQuery("Повтор выбранного изречения")

        seen.add(key)

    return primary, relating


class Corpus:
    """Индекс материалов и операции извлечения."""

    def __init__(self) -> None:
        self._entries: dict[str, _Entry] = {}
        self._by_key: dict[str, list[str]] = defaultdict(list)
        self._by_hexagram: dict[int, list[str]] = defaultdict(list)
        self._order: dict[str, int] = {}

    @classmethod
    def load(
        cls,
        public_index: str | Path,
        private_index: str | Path | None = None,
    ) -> Corpus:
        corpus = cls()
        corpus._load_index(Path(public_index), "public")

        if private_index is not None:
            corpus._load_index(Path(private_index), "private")

        return corpus

    def _load_index(self, path: Path, expected_access: str) -> None:
        path = path.resolve()

        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise InvalidIndex("Не удалось загрузить индекс") from exc

        if not isinstance(data, dict):
            raise InvalidIndex("Корень индекса должен быть объектом")

        if not REQUIRED_INDEX_FIELDS <= data.keys():
            raise InvalidIndex("Отсутствуют обязательные поля индекса")

        version = data["schema_version"]

        if not (
            type(version) is int and version == 2
            or isinstance(version, str) and version in ("2", "2.0")
        ):
            raise InvalidIndex("Неподдерживаемая версия индекса")

        if data["access"] != expected_access:
            raise InvalidIndex("Неверный уровень доступа индекса")

        if not isinstance(data["records"], list):
            raise InvalidIndex("records должен быть списком")

        if not isinstance(data["hexagrams"], (dict, list)):
            raise InvalidIndex("Некорректное поле hexagrams")

        if not isinstance(data["source_files"], (dict, list)):
            raise InvalidIndex("Некорректное поле source_files")

        sources = _normalize_sources(data["sources"])
        root = path.parent
        paths: dict[str, Path] = {}

        for record in data["records"]:
            _validate_record(record, sources)

            record_id = record["id"]

            if record_id in self._entries:
                raise InvalidIndex("Повтор идентификатора записи")

            filename = record["file"]

            if filename not in paths:
                paths[filename] = _resolve_file(root, filename)

            source = sources[record["source_id"]]

            self._order[record_id] = len(self._entries)

            self._entries[record_id] = _Entry(
                record=record,
                path=paths[filename],
                access=expected_access,
                source=source,
                author=record.get("author", source.get("author")),
            )

            keys = _unique([
                record["key"],
                *record.get("related_keys", []),
            ])

            numbers: set[int] = set()

            for key in keys:
                self._by_key[key].append(record_id)
                number = _validate_key(key, InvalidIndex)

                if number is not None:
                    numbers.add(number)

            for number in numbers:
                self._by_hexagram[number].append(record_id)

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def ids(self) -> tuple[str, ...]:
        """Все ID в исходном порядке индексов."""
        return tuple(self._entries)

    @property
    def keys(self) -> tuple[str, ...]:
        """Все доступные структурные ключи."""
        return tuple(self._by_key)

    def lookup(
        self,
        *,
        ids: Iterable[str] | None = None,
        keys: Iterable[str] | None = None,
    ) -> tuple[str, ...]:
        """Точный поиск с устойчивым устранением повторов."""

        requested_ids = _query_values(ids, "ids")
        requested_keys = _query_values(keys, "keys")

        if not requested_ids and not requested_keys:
            raise InvalidQuery("Укажите хотя бы один ID или ключ")

        for record_id in requested_ids:
            if record_id not in self._entries:
                raise UnknownRecord("Неизвестный идентификатор записи")

        for key in requested_keys:
            _validate_key(key)

        result = dict.fromkeys(requested_ids)

        for key in requested_keys:
            for record_id in self._by_key.get(key, ()):
                result.setdefault(record_id, None)

        return tuple(result)

    def _metadata(self, record_id: str) -> dict[str, Any]:
        entry = self._entries[record_id]
        record = entry.record

        result = {
            field: deepcopy(record[field])
            for field in METADATA_FIELDS
            if field in record
        }

        result["source"] = entry.source["title"]
        for field in ("edition", "language", "url", "rights"):
            if field in entry.source:
                result[field] = entry.source[field]
        result["author"] = entry.author
        result["access"] = entry.access

        return result

    def search(
        self,
        *,
        ids: Iterable[str] | None = None,
        keys: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Возвращает только метаданные, без локаторов и текстов."""

        return [
            self._metadata(record_id)
            for record_id in self.lookup(ids=ids, keys=keys)
        ]

    def _extract_ids(
        self,
        record_ids: tuple[str, ...],
    ) -> list[dict[str, Any]]:
        by_file: dict[Path, list[str]] = defaultdict(list)

        for record_id in record_ids:
            by_file[self._entries[record_id].path].append(record_id)

        result: dict[str, dict[str, Any]] = {}

        for path, group in by_file.items():
            fragments = _markdown_fragments(path)

            for record_id in group:
                record = self._entries[record_id].record
                anchor = record["anchor"]

                if anchor not in fragments:
                    raise FragmentError("Якорь записи не найден")

                item = self._metadata(record_id)
                item["locator"] = deepcopy(record["locator"])
                item["text"] = fragments[anchor]

                result[record_id] = item

        return [result[record_id] for record_id in record_ids]

    def extract(
        self,
        ids: Iterable[str],
    ) -> list[dict[str, Any]]:
        """Извлекает тексты по известным идентификаторам."""
        return self._extract_ids(self.lookup(ids=ids))

    def fetch(
        self,
        *,
        ids: Iterable[str] | None = None,
        keys: Iterable[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Находит материалы и извлекает их тексты."""
        return [compact_record(item) for item in self._extract_ids(self.lookup(ids=ids, keys=keys))]

    def validate_files(self) -> int:
        """Проверяет все файлы и якоря без накопления текстов корпуса."""

        by_file: dict[Path, list[str]] = defaultdict(list)

        for entry in self._entries.values():
            by_file[entry.path].append(entry.record["anchor"])

        checked = 0

        for path, anchors in by_file.items():
            fragments = _markdown_fragments(path)

            for anchor in anchors:
                if anchor not in fragments:
                    raise FragmentError("Якорь записи не найден")

                checked += 1

        return checked

    def plan(
        self,
        calculation: Mapping[str, Any],
        *,
        policy: Policy = DEFAULT_POLICY,
        include_additional: bool = True,
    ) -> Plan:
        """Формирует план выдачи на основании готового результата #8."""

        primary, relating = _validate_calculation(calculation)

        groups: list[Group] = []
        initial: dict[str, None] = {}

        def add_group(
            key: str,
            priority: str | None,
            role: str,
            *,
            wings_only: bool = False,
        ) -> None:
            group_ids = []

            for record_id in self._by_key.get(key, ()):
                record = self._entries[record_id].record

                if wings_only and record["key"] != key:
                    continue

                if policy.accepts(
                    record,
                    reference=role == "reference",
                    wings_only=wings_only,
                ):
                    group_ids.append(record_id)
                    initial.setdefault(record_id, None)

            if role in ("selected", "reference"):
                has_original = any(
                    self._entries[record_id].record["material"] == "original"
                    and self._entries[record_id].record["key"] == key
                    and (
                        self._entries[record_id].record["source_id"],
                        self._entries[record_id].record["layer"],
                    ) in policy.originals
                    for record_id in group_ids
                )

                if not has_original:
                    raise InvalidIndex(
                        f"Нет основного оригинала для ключа {key}"
                    )

            if group_ids or role != "context":
                groups.append(Group(
                    key=key,
                    priority=priority,
                    role=role,
                    ids=tuple(group_ids),
                ))

        selected_numbers: dict[int, None] = {}

        for statement in calculation["selected_statements"]:
            key = statement["key"]
            add_group(key, statement["priority"], "selected")

            number = _validate_key(key)

            if number is not None:
                selected_numbers.setdefault(number, None)

        special_case = (
            len(calculation["changing_lines"]) == 6
            and primary in (1, 2)
        )

        if special_case:
            if relating is None:
                raise InvalidQuery("Отсутствует производная гексаграмма")

            add_group(
                f"{relating:02d}:judgment",
                None,
                "reference",
            )

            if policy.reference_with_commentary:
                selected_numbers.setdefault(relating, None)

        numbers = [primary]

        if relating is not None:
            numbers.append(relating)

        if policy.include_hexagram_wings:
            context_numbers = (
                numbers
                if policy.wings_for_both_hexagrams
                else selected_numbers
            )

            for number in context_numbers:
                add_group(
                    f"{number:02d}:hexagram",
                    None,
                    "context",
                    wings_only=True,
                )

        additional = ()
        if include_additional:
            candidates: set[str] = set()
            for number in numbers:
                candidates.update(self._by_hexagram.get(number, ()))
            additional = tuple(sorted(
                candidates.difference(initial),
                key=self._order.__getitem__,
            ))

        return Plan(
            groups=tuple(groups),
            initial_ids=tuple(initial),
            additional_ids=additional,
        )

    def catalog(
        self,
        calculation: Mapping[str, Any],
        *,
        policy: Policy = DEFAULT_POLICY,
    ) -> list[dict[str, Any]]:
        """Дополнительный перечень без локаторов и текстов."""

        plan = self.plan(calculation, policy=policy)

        return [
            compact_record(self._metadata(record_id))
            for record_id in plan.additional_ids
        ]

    def initial(
        self,
        calculation: Mapping[str, Any],
        *,
        policy: Policy = DEFAULT_POLICY,
    ) -> dict[str, Any]:
        """Формирует полную первоначальную выдачу Q8."""

        plan = self.plan(calculation, policy=policy, include_additional=False)

        return {
            "calculation": deepcopy(dict(calculation)),
            "groups": [
                {
                    "key": group.key,
                    "priority": group.priority,
                    "role": group.role,
                    "ids": list(group.ids),
                }
                for group in plan.groups
            ],
            "materials": self.fetch(ids=plan.initial_ids),
        }
