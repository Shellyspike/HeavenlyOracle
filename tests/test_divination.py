import re
from collections import Counter
from itertools import product
from pathlib import Path

import pytest

from heavenly_oracle import divination


ROOT = Path(__file__).resolve().parents[1]
TRIGRAM_PATTERNS = {
    "乾": "111", "兌": "110", "離": "101", "震": "100",
    "巽": "011", "坎": "010", "艮": "001", "坤": "000",
}


def read_independent_table():
    path = ROOT / "tests" / "data" / "king_wen_aoyi.txt"
    records = [line.split() for line in path.read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#")]
    assert len(records) == 64
    return {int(number): pattern for number, pattern in records}


def read_canonical_table():
    text = (ROOT / "sources" / "zhou-yi" / "text.md").read_text(encoding="utf-8")
    quick_table, ordered_names = text.split("## 六十四卦速查表", 1)[1].split("## 上下經卦名次序", 1)
    ordered_names = ordered_names.split("</table>", 1)[0]
    names = re.findall(r'<li(?:\s[^>]*)?><a\b[^>]*>([^<]+)</a></li>', ordered_names)
    assert len(names) == len(set(names)) == 64

    rows = [line.strip("|").split("|") for line in quick_table.splitlines()
            if line.startswith("|")]
    upper_names = [cell.strip().split()[1] for cell in rows[0][1:]]
    canonical = {}
    for row in rows[2:]:
        lower = row[0].strip().split()[1]
        for upper, cell in zip(upper_names, row[1:], strict=True):
            name = re.search(r"\[([^\]]+)\]\(", cell).group(1)
            number = names.index(name) + 1
            canonical[number] = (name, lower, upper)
    assert len(canonical) == 64
    return canonical


GOLDEN = read_independent_table()
CANONICAL = read_canonical_table()


def reference_hexagram(number):
    name, lower, upper = CANONICAL[number]
    return {
        "number": number,
        "name": name,
        "lines": ["yang" if bit == "1" else "yin" for bit in GOLDEN[number]],
        "lower_trigram": lower,
        "upper_trigram": upper,
    }


def reference_statements(source, target, changed_positions):
    """Translate the approved business-rule table into the expected output."""
    unchanged = set(range(1, 7)) - set(changed_positions)
    count = len(changed_positions)
    source_key, target_key = f"{source:02d}", f"{target:02d}"
    if count == 0:
        keys = [f"{source_key}:judgment"]
    elif count == 1:
        keys = [f"{source_key}:line:{changed_positions[0]}"]
    elif count == 2:
        keys = [f"{source_key}:line:{max(changed_positions)}", f"{source_key}:line:{min(changed_positions)}"]
    elif count == 3:
        keys = [f"{source_key}:judgment", f"{target_key}:judgment"]
        if GOLDEN[source][0] == GOLDEN[target][0]:
            keys.reverse()
    elif count == 4:
        keys = [f"{target_key}:line:{min(unchanged)}", f"{target_key}:line:{max(unchanged)}"]
    elif count == 5:
        keys = [f"{target_key}:line:{next(iter(unchanged))}"]
    elif source == 1:
        keys = ["01:special:yong9"]
    elif source == 2:
        keys = ["02:special:yong6"]
    else:
        keys = [f"{target_key}:judgment"]
    priorities = ["main", "secondary"] if len(keys) == 2 else [None]
    return [{"key": key, "priority": priority} for key, priority in zip(keys, priorities)]


def reference_result(source, target):
    # Derive the inputs from independent source/target patterns, instead of
    # calculating expected hexagrams from the implementation's line states.
    values_by_transition = {
        ("0", "0"): 8, ("0", "1"): 6,
        ("1", "0"): 9, ("1", "1"): 7,
    }
    transitions = list(zip(GOLDEN[source], GOLDEN[target], strict=True))
    changed = [position for position, (before, after) in enumerate(transitions, start=1)
               if before != after]
    values = [values_by_transition[pair] for pair in transitions]
    return {
        "method": "three_coins",
        "line_values": values,
        "primary_hexagram": reference_hexagram(source),
        "relating_hexagram": reference_hexagram(target) if changed else None,
        "changing_lines": changed,
        "selected_statements": reference_statements(source, target, changed),
    }


@pytest.mark.parametrize(
    ("coins", "expected"),
    [
        ((2, 2, 2), 6),
        ((2, 2, 3), 7),
        ((2, 3, 2), 7),
        ((3, 2, 2), 7),
        ((2, 3, 3), 8),
        ((3, 2, 3), 8),
        ((3, 3, 2), 8),
        ((3, 3, 3), 9),
    ],
)
def test_all_coin_triples(coins, expected):
    assert divination.coin_line_value(coins) == expected


def test_coin_distribution():
    counts = Counter(divination.coin_line_value(coins) for coins in product((2, 3), repeat=3))
    assert counts == {6: 1, 7: 3, 8: 3, 9: 1}


def test_independent_and_canonical_tables_agree():
    assert set(GOLDEN) == set(CANONICAL) == set(range(1, 65))
    assert len(set(GOLDEN.values())) == 64
    for number, (_, lower, upper) in CANONICAL.items():
        assert GOLDEN[number] == TRIGRAM_PATTERNS[lower] + TRIGRAM_PATTERNS[upper]


@pytest.mark.parametrize("number", range(1, 65))
def test_all_hexagrams(number):
    values = [7 if bit == "1" else 8 for bit in GOLDEN[number]]
    result = divination.calculate_three_coins(values)
    assert result["primary_hexagram"] == reference_hexagram(number)
    assert result["relating_hexagram"] is None


@pytest.mark.parametrize(("source", "target"), list(product(range(1, 65), repeat=2)))
def test_every_six_line_state(source, target):
    expected = reference_result(source, target)
    assert divination.divine("three_coins", expected["line_values"]) == expected


def test_full_reference_covers_all_state_combinations():
    results = [reference_result(source, target) for source, target in product(range(1, 65), repeat=2)]
    assert len({tuple(result["line_values"]) for result in results}) == 4096
    assert Counter(len(result["changing_lines"]) for result in results) == {
        0: 64, 1: 384, 2: 960, 3: 1280, 4: 960, 5: 384, 6: 64,
    }


def test_random_cast_uses_six_three_coin_throws(monkeypatch):
    coins = iter((2, 2, 2, 2, 2, 3, 2, 3, 3, 3, 3, 3, 2, 3, 3, 2, 2, 3))
    calls = []

    def fixed_choice(options):
        assert options == (2, 3)
        calls.append(options)
        return next(coins)

    monkeypatch.setattr(divination, "choice", fixed_choice)
    assert divination.divine() == reference_result(64, 41)
    assert len(calls) == 18


def test_fixed_values_do_not_generate_throws(monkeypatch):
    def unexpected_throw():
        pytest.fail("A deterministic calculation must not generate throws")

    monkeypatch.setattr(divination, "generate_line_values", unexpected_throw)
    values = [7] * 6
    result = divination.divine(line_values=values)
    assert result == reference_result(1, 1)
    assert result["line_values"] is not values


@pytest.mark.parametrize("coins", [
    (), (2, 3), (2, 2, 2, 3), (1, 2, 3), (2, 3, 4),
    (2, 3, True), (2, 3, 2.0), (2, "3", 2), "223", b"223", 6,
    {2, 3}, {0: 2, 1: 2, 2: 3}, None,
])
def test_invalid_coins(coins):
    with pytest.raises(ValueError):
        divination.coin_line_value(coins)


@pytest.mark.parametrize("values", [
    (), [7] * 5, [7] * 7, [5, 7, 7, 7, 7, 7], [10, 7, 7, 7, 7, 7],
    [6.0, 7, 7, 7, 7, 7], [True, 7, 7, 7, 7, 7], ["6", 7, 7, 7, 7, 7],
    "777777", b"777777", 7, {6, 7, 8, 9}, {i: 7 for i in range(6)}, None,
])
def test_invalid_line_values(values):
    with pytest.raises(ValueError):
        divination.calculate_three_coins(values)
    if values is not None:
        with pytest.raises(ValueError):
            divination.divine("three_coins", values)


@pytest.mark.parametrize("method", ["yarrow", "three-coins", "", None, 1])
def test_unsupported_method(method, monkeypatch):
    def unexpected_throw():
        pytest.fail("The method must be validated before generation")

    monkeypatch.setattr(divination, "generate_line_values", unexpected_throw)
    with pytest.raises(ValueError):
        divination.divine(method)
    with pytest.raises(ValueError):
        divination.divine(method, [7] * 6)
