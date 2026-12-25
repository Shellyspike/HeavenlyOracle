"""Тесты поиска и извлечения материалов HeavenlyOracle."""

from __future__ import annotations

import importlib
import itertools
import json
import os
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from heavenly_oracle.retrieval import (
    DEFAULT_POLICY,
    Corpus,
    FragmentError,
    InvalidIndex,
    InvalidQuery,
    UnknownRecord,
)


def structural_keys():
    for number in range(1, 65):
        yield f"{number:02d}:judgment"

        for line in range(1, 7):
            yield f"{number:02d}:line:{line}"

    yield "01:special:yong9"
    yield "02:special:yong6"


ALL_KEYS = tuple(structural_keys())


def make_index(root: Path, access: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)

    records = []
    sources = {}
    blocks = []

    def add(
        key,
        source,
        material,
        layer,
        *,
        related=None,
        author=None,
        record_id=None,
    ):
        sources.setdefault(source, {
            "title": f"Тестовый источник {source}",
            "author": f"Автор {source}",
        })

        number, part = key.split(":", 1)
        kind = part.split(":", 1)[0]

        record_id = record_id or f"{access}-{len(records):05d}"
        anchor = f"anchor-{record_id}"

        record = {
            "id": record_id,
            "key": key,
            "hexagram": int(number),
            "source_id": source,
            "material": material,
            "layer": layer,
            "kind": kind,
            "file": "materials.md",
            "anchor": anchor,
            "locator": [{"path": "unrelated/path.md", "ranges": [[1, 1]], "source_urls": [], "printed_pages": []}],
        }

        if kind == "line":
            record["line"] = int(part.rsplit(":", 1)[1])

        if kind == "special":
            record["special"] = part.rsplit(":", 1)[1]

        if related is not None:
            record["related_keys"] = related

        if author is not None:
            record["author"] = author

        records.append(record)

        blocks.append(
            f'<a id="{anchor}"></a>\n\n'
            f'## Тестовый заголовок {record_id}\n\n'
            f'Тестовый текст {record_id}\n\n'
            f'Второй абзац {record_id}\n\n'
        )

    if access == "public":
        for key in ALL_KEYS:
            add(key, "zhouyi", "original", "jing")
            add(key, "zhu-xi", "original", "jing")
            add(key, "wang-bi", "original", "jing")
            add(key, "legge-1882", "translation", "jing")
            add(key, "zhu-xi", "commentary", "jing")
            add(key, "wang-bi", "commentary", "jing")

            layer = "tuan" if key.endswith("judgment") else "xiao-xiang"

            add(key, "zhouyi", "commentary", layer)
            add(key, "legge-1882", "translation", layer)

        for number in range(1, 65):
            add(
                f"{number:02d}:hexagram",
                "zhouyi",
                "commentary",
                "da-xiang",
            )

        add(
            "03:judgment",
            "han-kangbo-siku",
            "commentary",
            "xici-xia",
            related=["01:judgment", "02:judgment"],
            author="Особый автор",
            record_id="linked",
        )

        add(
            "01:judgment",
            "legge-1882",
            "commentary",
            "translator-note",
            related=["01:judgment"],
            record_id="note",
        )

        add(
            "04:line:3",
            "wang-bi",
            "commentary",
            "jing",
            related=["01:line:1"],
            record_id="cross",
        )

    else:
        for key in ALL_KEYS:
            add(key, "shchutsky-1993", "translation", "third-layer")
            add(
                key,
                "shchutsky-1993",
                "interpretation",
                "shchutsky-reading",
            )

        for number in range(1, 65):
            add(
                f"{number:02d}:judgment",
                "shchutsky-1993",
                "translation",
                "second-layer",
            )

    data = {
        "schema_version": 2,
        "access": access,
        "hexagrams": list(range(1, 65)),
        "sources": sources,
        "source_files": ["materials.md"],
        "records": records,
    }

    path = root / "index.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    (root / "materials.md").write_text(
        "".join(blocks),
        encoding="utf-8",
    )

    return path


@pytest.fixture(scope="session")
def indexes(tmp_path_factory):
    root = tmp_path_factory.mktemp("retrieval")

    return (
        make_index(root / "public", "public"),
        make_index(root / "private", "private"),
    )


@pytest.fixture(scope="session")
def public(indexes):
    return Corpus.load(indexes[0])


@pytest.fixture(scope="session")
def combined(indexes):
    return Corpus.load(*indexes)


def synthetic_number(bits):
    mask = sum(bit << index for index, bit in enumerate(bits))

    if mask == 63:
        return 1

    if mask == 0:
        return 2

    return mask + 2


def synthetic_hexagram(bits):
    number = synthetic_number(bits)

    return {
        "number": number,
        "name": f"Тестовая гексаграмма {number}",
        "lines": list(bits),
        "lower_trigram": list(bits[:3]),
        "upper_trigram": list(bits[3:]),
    }


def expected_q1(primary, relating, changing):
    count = len(changing)

    def judgment(number, priority=None):
        return {
            "key": f"{number:02d}:judgment",
            "priority": priority,
        }

    def line(number, position, priority=None):
        return {
            "key": f"{number:02d}:line:{position}",
            "priority": priority,
        }

    if count == 0:
        return [judgment(primary)]

    if count == 1:
        return [line(primary, changing[0])]

    if count == 2:
        return [
            line(primary, min(changing), "secondary"),
            line(primary, max(changing), "main"),
        ]

    if count == 3:
        if 1 in changing:
            return [
                judgment(primary, "main"),
                judgment(relating, "secondary"),
            ]

        return [
            judgment(primary, "secondary"),
            judgment(relating, "main"),
        ]

    unchanged = [
        position
        for position in range(1, 7)
        if position not in changing
    ]

    if count == 4:
        return [
            line(relating, min(unchanged), "main"),
            line(relating, max(unchanged), "secondary"),
        ]

    if count == 5:
        return [line(relating, unchanged[0])]

    if primary in (1, 2):
        special = "yong9" if primary == 1 else "yong6"

        return [{
            "key": f"{primary:02d}:special:{special}",
            "priority": None,
        }]

    return [judgment(relating)]


def synthetic_calculation(values):
    bits = tuple(int(value in (7, 9)) for value in values)

    changing = [
        index
        for index, value in enumerate(values, 1)
        if value in (6, 9)
    ]

    primary = synthetic_hexagram(bits)

    relating = None

    if changing:
        changed = tuple(
            1 - bit if index in changing else bit
            for index, bit in enumerate(bits, 1)
        )

        relating = synthetic_hexagram(changed)

    selected = expected_q1(
        primary["number"],
        None if relating is None else relating["number"],
        changing,
    )

    return {
        "method": "three_coins",
        "line_values": list(values),
        "primary_hexagram": primary,
        "relating_hexagram": relating,
        "changing_lines": changing,
        "selected_statements": selected,
    }


def assert_plan(corpus, calculation):
    plan = corpus.plan(calculation)

    primary = calculation["primary_hexagram"]["number"]
    relating = calculation["relating_hexagram"]
    changing = calculation["changing_lines"]

    selected = [
        (group.key, group.priority)
        for group in plan.groups
        if group.role == "selected"
    ]

    assert selected == [
        (item["key"], item["priority"])
        for item in calculation["selected_statements"]
    ]

    assert len(set(plan.initial_ids)) == len(plan.initial_ids)
    assert len(set(plan.additional_ids)) == len(plan.additional_ids)

    assert set(plan.initial_ids).isdisjoint(plan.additional_ids)

    assert set(plan.initial_ids) == {
        record_id
        for group in plan.groups
        for record_id in group.ids
    }

    references = [
        group for group in plan.groups if group.role == "reference"
    ]

    if len(changing) == 6 and primary in (1, 2):
        assert len(references) == 1
        assert references[0].key == f'{relating["number"]:02d}:judgment'
        assert references[0].priority is None
    else:
        assert not references

    return plan


def test_key_count():
    assert len(ALL_KEYS) == 450
    assert len(set(ALL_KEYS)) == 450


def test_public_and_private_separation(public, combined):
    assert len(public) < len(combined)

    assert {
        item["access"]
        for item in public.search(keys=["01:judgment"])
    } == {"public"}

    assert {
        item["access"]
        for item in combined.search(keys=["01:judgment"])
    } == {"public", "private"}


def test_exact_related_keys_and_deduplication(public):
    ids = public.lookup(keys=["01:judgment"])

    assert "linked" in ids
    assert ids.count("note") == 1
    assert "linked" not in public.lookup(keys=["01:line:1"])

    repeated = public.lookup(
        ids=["note", "note"],
        keys=["01:judgment", "02:judgment", "01:judgment"],
    )

    assert repeated[0] == "note"
    assert repeated.count("linked") == 1
    assert repeated.count("note") == 1

    assert repeated == public.lookup(
        ids=["note"],
        keys=["01:judgment", "02:judgment"],
    )


def test_stable_order(public, combined):
    key = "01:judgment"

    public_ids = public.lookup(keys=[key])
    combined_ids = combined.lookup(keys=[key])

    assert combined_ids[:len(public_ids)] == public_ids


def test_author_override(public):
    item = public.search(ids=["linked"])[0]

    assert item["author"] == "Особый автор"
    assert item["source_id"] == "han-kangbo-siku"


def test_metadata_has_no_text_or_locator(public):
    result = public.search(keys=["01:judgment"])

    for item in result:
        assert set(item).isdisjoint({
            "text",
            "locator",
            "file",
            "anchor",
            "path",
        })

        assert {"id", "key", "source", "author", "kind"} <= item.keys()


def test_markdown_extraction_uses_anchor(public):
    item = public.fetch(ids=["linked"])[0]

    assert item["text"] == (
        "Тестовый текст linked\n\nВторой абзац linked"
    )

    assert item["locator"][0]["path"] == "unrelated/path.md"
    assert "<a id=" not in item["text"]
    assert "## Тестовый заголовок" not in item["text"]


def test_all_synthetic_fragments(combined):
    assert combined.validate_files() == len(combined)

    records = combined.extract(combined.ids)

    assert len(records) == len(combined)

    for item in records:
        record_id = item["id"]

        assert item["text"] == (
            f"Тестовый текст {record_id}\n\n"
            f"Второй абзац {record_id}"
        )


def test_initial_response(combined):
    calculation = synthetic_calculation([7] * 6)
    original = deepcopy(calculation)

    response = combined.initial(calculation)

    assert calculation == original
    assert response["calculation"] == calculation

    materials = response["materials"]
    assert set(response) == {"calculation", "groups", "materials"}
    additional = combined.catalog(calculation)
    fields = {"id", "key", "related_keys", "source_id", "source", "author",
              "material", "layer", "kind"}
    for row in materials + additional:
        assert fields - {"related_keys"} <= row.keys() <= fields | {"locator", "text"}
    assert materials == combined.fetch(ids=[item["id"] for item in materials])
    assert not combined.plan(calculation, include_additional=False).additional_ids

    assert all("text" in row and "locator" in row for row in materials)

    assert all(
        "text" not in row and "locator" not in row
        for row in additional
    )

    assert {row["id"] for row in materials}.isdisjoint(
        row["id"] for row in additional
    )

    assert "linked" in {row["id"] for row in materials}
    assert "note" in {row["id"] for row in additional}
    assert "cross" in {row["id"] for row in additional}

    assert any(
        item["layer"] == "third-layer"
        for item in materials
    )

    assert not any(
        item["layer"] in {
            "shchutsky-reading",
            "translator-note",
        }
        for item in materials
    )

    assert any(
        item["layer"] == "da-xiang"
        for item in materials
    )

    assert any(
        item["source_id"] == "zhu-xi"
        and item["material"] == "commentary"
        for item in materials
    )

    assert any(
        item["source_id"] == "wang-bi"
        for item in additional
    )


def test_policy_is_replaceable(combined):
    calculation = synthetic_calculation([7] * 6)

    policy = replace(
        DEFAULT_POLICY,
        translations=DEFAULT_POLICY.translations - {
            ("shchutsky-1993", "second-layer"),
        },
    )

    result = combined.initial(calculation, policy=policy)

    assert not any(
        item["layer"] == "second-layer"
        for item in result["materials"]
    )


@pytest.mark.parametrize(
    ("values", "selected", "reference"),
    [
        ([9] * 6, "01:special:yong9", "02:judgment"),
        ([6] * 6, "02:special:yong6", "01:judgment"),
    ],
)
def test_special_reference(combined, values, selected, reference):
    result = combined.initial(synthetic_calculation(values))

    groups = result["groups"]

    assert groups[0]["key"] == selected

    group = next(group for group in groups if group["role"] == "reference")

    assert group["key"] == reference
    assert group["priority"] is None

    reference_items = [
        item for item in result["materials"]
        if item["id"] in group["ids"]
    ]

    assert {item["material"] for item in reference_items} == {
        "original",
        "translation",
    }


def test_full_corpus_available_outside_reading(public):
    calculation = synthetic_calculation([7] * 6)
    response = public.initial(calculation)

    listed = {
        item["id"]
        for item in response["materials"] + public.catalog(calculation)
    }

    other = public.fetch(keys=["64:line:6"])

    assert other
    assert any(item["id"] not in listed for item in other)


def test_does_not_recalculate_selected_statements(public):
    calculation = synthetic_calculation([9, 9, 7, 7, 7, 7])

    calculation["selected_statements"].reverse()

    for item in calculation["selected_statements"]:
        item["priority"] = (
            "secondary" if item["priority"] == "main" else "main"
        )

    plan = public.plan(calculation)

    assert [
        (group.key, group.priority)
        for group in plan.groups
        if group.role == "selected"
    ] == [
        (item["key"], item["priority"])
        for item in calculation["selected_statements"]
    ]


def test_returned_metadata_is_independent(public):
    item = public.search(ids=["linked"])[0]
    item["related_keys"].append("64:judgment")

    fresh = public.search(ids=["linked"])[0]

    assert "64:judgment" not in fresh["related_keys"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"ids": []},
        {"keys": []},
        {"ids": "linked"},
        {"ids": [""]},
        {"ids": [None]},
        {"keys": "01:judgment"},
        {"keys": ["1:judgment"]},
        {"keys": ["01:judg"]},
        {"keys": ["01:line:0"]},
        {"keys": ["01:line:7"]},
        {"keys": ["65:judgment"]},
        {"keys": ["03:special:yong9"]},
        {"keys": ["01:special:yong6"]},
        {"keys": ["01:judgment "]},
        {"keys": [123]},
        {"keys": {"01:judgment"}},
    ],
)
def test_invalid_queries(public, kwargs):
    with pytest.raises(InvalidQuery):
        public.search(**kwargs)


def test_unknown_id(public):
    with pytest.raises(UnknownRecord):
        public.fetch(ids=["missing-record"])


def test_valid_key_without_matches(public):
    assert public.search(keys=["01:book-note"]) == []
    assert public.fetch(keys=["01:book-note"]) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("line_values", [7] * 5),
        ("line_values", [True] * 6),
        ("changing_lines", [1]),
        ("changing_lines", [1, 1]),
        ("primary_hexagram", {}),
        ("relating_hexagram", {}),
        ("selected_statements", []),
        ("selected_statements", [{"key": "01:judgment"}]),
        (
            "selected_statements",
            [{"key": "01:judgment", "priority": "wrong"}],
        ),
        (
            "selected_statements",
            [{"key": "02:judgment", "priority": None}],
        ),
    ],
)
def test_invalid_calculation(public, field, value):
    calculation = synthetic_calculation([7] * 6)
    calculation[field] = value

    with pytest.raises(InvalidQuery):
        public.plan(calculation)


def test_duplicate_ids_between_indexes(tmp_path):
    public_path = make_index(tmp_path / "p", "public")
    private_path = make_index(tmp_path / "q", "private")

    data = json.loads(private_path.read_text(encoding="utf-8"))
    data["records"][0]["id"] = "public-00000"

    private_path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(InvalidIndex):
        Corpus.load(public_path, private_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("key", "99:judgment"),
        ("hexagram", 2),
        ("hexagram", True),
        ("source_id", "missing"),
        ("file", "../outside.md"),
        ("file", "/outside.md"),
        ("related_keys", "01:judgment"),
        ("related_keys", ["01:line:8"]),
        ("anchor", ""),
        ("locator", ""),
        ("kind", "line"),
    ],
)
def test_invalid_index(tmp_path, field, value):
    path = make_index(tmp_path, "public")
    data = json.loads(path.read_text(encoding="utf-8"))

    data["records"][0][field] = value
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(InvalidIndex):
        Corpus.load(path)


def test_access_mismatch(tmp_path):
    path = make_index(tmp_path, "private")

    with pytest.raises(InvalidIndex):
        Corpus.load(path)


@pytest.mark.parametrize(
    "content",
    [
        '<a id="other"></a>\n\n## Заголовок\n\nТекст',
        '<a id="anchor-linked"></a>\n\nТекст',
        '<a id="anchor-linked"></a>\n\n## Заголовок\n\n',
        (
            '<a id="anchor-linked"></a>\n\n## Первый\n\nТекст\n\n'
            '<a id="anchor-linked"></a>\n\n## Второй\n\nТекст'
        ),
    ],
)
def test_invalid_markdown(tmp_path, content):
    path = make_index(tmp_path, "public")
    (tmp_path / "materials.md").write_text(content, encoding="utf-8")

    corpus = Corpus.load(path)

    with pytest.raises(FragmentError):
        corpus.fetch(ids=["linked"])


def test_missing_markdown_file(tmp_path):
    path = make_index(tmp_path, "public")
    (tmp_path / "materials.md").unlink()

    corpus = Corpus.load(path)

    assert corpus.search(ids=["linked"])

    with pytest.raises(FragmentError):
        corpus.fetch(ids=["linked"])


def oracle_catalog_index(corpus):
    """Независимый эталон принадлежности записей гексаграммам."""

    result = {number: set() for number in range(1, 65)}

    for item in corpus.search(ids=corpus.ids):
        keys = [item["key"], *item.get("related_keys", [])]

        for key in keys:
            prefix = key.partition(":")[0]

            if prefix.isdecimal() and 1 <= int(prefix) <= 64:
                result[int(prefix)].add(item["id"])

    return result


def check_exhaustive(corpus, calculate):
    catalog_index = oracle_catalog_index(corpus)
    distribution = Counter()
    special_cases = Counter()
    total = 0

    for values in itertools.product((6, 7, 8, 9), repeat=6):
        calculation = calculate(list(values))
        changing = calculation["changing_lines"]

        primary = calculation["primary_hexagram"]["number"]
        relating_raw = calculation["relating_hexagram"]

        relating = (
            None if relating_raw is None else relating_raw["number"]
        )

        expected_changes = [
            index
            for index, value in enumerate(values, 1)
            if value in (6, 9)
        ]

        assert sorted(changing) == expected_changes

        expected = expected_q1(primary, relating, expected_changes)
        actual = calculation["selected_statements"]

        assert {item["key"] for item in actual} == {
            item["key"] for item in expected
        }

        if len(expected) == 2:
            assert {
                item["key"]: item["priority"] for item in actual
            } == {
                item["key"]: item["priority"] for item in expected
            }

        plan = assert_plan(corpus, calculation)

        expected_ids = set(catalog_index[primary])

        if relating is not None:
            expected_ids.update(catalog_index[relating])

        assert set(plan.additional_ids) == (
            expected_ids - set(plan.initial_ids)
        )

        for group in plan.groups:
            if group.role != "selected":
                continue

            items = corpus.search(ids=group.ids)

            assert any(
                item["key"] == group.key
                and item["source_id"] == "zhouyi"
                and item["material"] == "original"
                for item in items
            )

            assert any(
                item["key"] == group.key
                and item["source_id"] == "legge-1882"
                and item["material"] == "translation"
                for item in items
            )

            assert any(
                item["key"] == group.key
                and item["source_id"] == "zhu-xi"
                and item["material"] == "commentary"
                for item in items
            )

        distribution[len(changing)] += 1

        if len(changing) == 6 and primary in (1, 2):
            special_cases[primary] += 1

        total += 1

    assert total == 4096

    assert distribution == {
        0: 64,
        1: 384,
        2: 960,
        3: 1280,
        4: 960,
        5: 384,
        6: 64,
    }

    assert special_cases == {1: 1, 2: 1}


def test_4096_public(public):
    check_exhaustive(public, synthetic_calculation)


def test_4096_combined(combined):
    check_exhaustive(combined, synthetic_calculation)


def load_calculator():
    target = os.environ.get("HO_CALCULATOR", "heavenly_oracle.divination:calculate_three_coins")

    if not target:
        pytest.skip("Не задан HO_CALCULATOR для алгоритма #8")

    module_name, separator, function_name = target.partition(":")

    if not separator:
        pytest.fail("HO_CALCULATOR должен иметь формат module:function")

    module = importlib.import_module(module_name)

    return getattr(module, function_name)


@pytest.fixture(scope="session")
def real_public():
    path = os.environ.get("HO_PUBLIC_INDEX", str(Path(__file__).resolve().parents[1] / "knowledge/index.json"))

    if not path:
        pytest.skip("Не задан HO_PUBLIC_INDEX")

    return Corpus.load(path)


@pytest.fixture(scope="session")
def real_combined():
    public_path = os.environ.get("HO_PUBLIC_INDEX", str(Path(__file__).resolve().parents[1] / "knowledge/index.json"))
    private_path = os.environ.get("HO_PRIVATE_INDEX", str(Path(__file__).resolve().parents[1] / "knowledge_private/index.json"))

    if not public_path or not private_path or not Path(private_path).is_file():
        pytest.skip("Не заданы локальные public/private индексы")

    return Corpus.load(public_path, private_path)


def test_real_public_coverage(real_public):
    records = real_public.search(ids=real_public.ids)

    groups = [
        ("zhouyi", "original", "jing"),
        ("legge-1882", "translation", "jing"),
        ("zhu-xi", "commentary", "jing"),
    ]

    for source_id, material, layer in groups:
        keys = [
            item["key"]
            for item in records
            if item["source_id"] == source_id
            and item["material"] == material
            and item["layer"] == layer
        ]

        assert len(keys) == 450
        assert set(keys) == set(ALL_KEYS)


def test_real_private_coverage(real_combined):
    records = real_combined.search(ids=real_combined.ids)

    for material, layer in (
        ("translation", "third-layer"),
        ("interpretation", "shchutsky-reading"),
    ):
        keys = [
            item["key"]
            for item in records
            if item["access"] == "private"
            and item["material"] == material
            and item["layer"] == layer
        ]

        assert len(keys) == 450
        assert set(keys) == set(ALL_KEYS)


def test_real_public_files(real_public):
    assert real_public.validate_files() == len(real_public)


def test_real_combined_files(real_combined):
    assert real_combined.validate_files() == len(real_combined)


def test_real_algorithm_public_4096(real_public):
    check_exhaustive(real_public, load_calculator())


def test_real_algorithm_combined_4096(real_combined):
    check_exhaustive(real_combined, load_calculator())


def test_real_initial_smoke(real_combined):
    calculate = load_calculator()

    samples = [
        [7, 7, 7, 7, 7, 7],
        [9, 7, 7, 7, 7, 7],
        [9, 9, 7, 7, 7, 7],
        [9, 9, 9, 7, 7, 7],
        [7, 9, 9, 9, 7, 7],
        [9, 9, 9, 9, 7, 7],
        [9, 9, 9, 9, 9, 7],
        [9, 6, 9, 6, 9, 6],
        [9, 9, 9, 9, 9, 9],
        [6, 6, 6, 6, 6, 6],
    ]

    for values in samples:
        calculation = calculate(values)
        response = real_combined.initial(calculation)
        plan = real_combined.plan(calculation)

        assert response["calculation"] == calculation

        assert tuple(
            item["id"] for item in response["materials"]
        ) == plan.initial_ids

        assert "additional" not in response
        catalog = real_combined.catalog(calculation)
        assert tuple(
            item["id"] for item in catalog
        ) == plan.additional_ids

        assert all(
            isinstance(item["text"], str) and bool(item["text"])
            for item in response["materials"]
        )

        assert all(
            "text" not in item and "locator" not in item
            for item in catalog
        )


def test_agreed_initial_materials(real_combined):
    calculation = load_calculator()([9, 7, 7, 7, 7, 7])
    result = real_combined.initial(calculation)
    materials = {item["id"]: item for item in result["materials"]}
    selected = next(group for group in result["groups"] if group["role"] == "selected")
    key = selected["key"]
    expected = {
        row["id"] for row in real_combined.search(keys=[key])
        if row["key"] == key and row["material"] in {"original", "translation"}
    }
    assert expected <= set(selected["ids"])
    contexts = [group for group in result["groups"] if group["role"] == "context"]
    assert len(contexts) == 2
    for group in contexts:
        assert group["priority"] is None
        rows = [materials[id_] for id_ in group["ids"]]
        assert {row["source_id"] for row in rows} == {"zhouyi", "zhu-xi", "legge-1882"}
        assert all(row["layer"] == "da-xiang" and row["key"] == group["key"] for row in rows)

    judgment = real_combined.initial(load_calculator()([7] * 6))
    assert {row["layer"] for row in judgment["materials"] if row["material"] == "translation"} >= {"jing", "second-layer", "third-layer"}
