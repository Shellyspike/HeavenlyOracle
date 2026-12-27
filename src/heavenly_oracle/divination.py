"""Three-coin divination and selection of statements according to Zhu Xi."""

from collections.abc import Sequence
from secrets import choice
from typing import Literal, TypedDict


THREE_COINS = "three_coins"
Polarity = Literal["yin", "yang"]
Priority = Literal["main", "secondary"]


class Hexagram(TypedDict):
    number: int
    name: str
    lines: list[Polarity]
    lower_trigram: str
    upper_trigram: str


class Statement(TypedDict):
    key: str
    priority: Priority | None


class DivinationResult(TypedDict):
    method: str
    line_values: list[int]
    primary_hexagram: Hexagram
    relating_hexagram: Hexagram | None
    changing_lines: list[int]
    selected_statements: list[Statement]


# Both the line order and the three-line patterns run from bottom to top.
LINE_STATES: dict[int, tuple[Polarity, Polarity]] = {
    6: ("yin", "yang"),
    7: ("yang", "yang"),
    8: ("yin", "yin"),
    9: ("yang", "yin"),
}
TRIGRAMS = {
    ("yang", "yang", "yang"): (0, "乾"),
    ("yang", "yang", "yin"): (1, "兌"),
    ("yang", "yin", "yang"): (2, "離"),
    ("yang", "yin", "yin"): (3, "震"),
    ("yin", "yang", "yang"): (4, "巽"),
    ("yin", "yang", "yin"): (5, "坎"),
    ("yin", "yin", "yang"): (6, "艮"),
    ("yin", "yin", "yin"): (7, "坤"),
}

# King Wen numbers from the canonical Zhou Yi quick-reference table.
# Rows are lower trigrams, columns are upper trigrams.
HEXAGRAM_NUMBERS = (
    (1, 43, 14, 34, 9, 5, 26, 11),
    (10, 58, 38, 54, 61, 60, 41, 19),
    (13, 49, 30, 55, 37, 63, 22, 36),
    (25, 17, 21, 51, 42, 3, 27, 24),
    (44, 28, 50, 32, 57, 48, 18, 46),
    (6, 47, 64, 40, 59, 29, 4, 7),
    (33, 31, 56, 62, 53, 39, 52, 15),
    (12, 45, 35, 16, 20, 8, 23, 2),
)
HEXAGRAM_NAMES = (
    "乾 坤 屯 蒙 需 訟 師 比 小畜 履 泰 否 同人 大有 謙 豫 "
    "隨 蠱 臨 觀 噬嗑 賁 剝 復 无妄 大畜 頤 大過 坎 離 咸 恒 "
    "遯 大壯 晉 明夷 家人 睽 蹇 解 損 益 夬 姤 萃 升 困 井 "
    "革 鼎 震 艮 漸 歸妹 豐 旅 巽 兌 渙 節 中孚 小過 既濟 未濟"
).split()


def _validated_values(values: Sequence[int], count: int, allowed: tuple[int, ...]) -> list[int]:
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes, bytearray)):
        raise ValueError(f"Expected an ordered sequence of {count} integers")
    result = list(values)
    if len(result) != count:
        raise ValueError(f"Expected exactly {count} values")
    if any(type(value) is not int or value not in allowed for value in result):
        raise ValueError(f"Each value must be an integer in {allowed}")
    return result


def coin_line_value(coins: Sequence[int]) -> int:
    """Return a line value for three coins (tails = 2, heads = 3)."""
    return sum(_validated_values(coins, 3, (2, 3)))


def throw_three_coins() -> tuple[tuple[int, int, int], int]:
    """Return three ordered coin values and their resulting line value."""
    sides = (2, 3)
    coins = (choice(sides), choice(sides), choice(sides))
    return coins, coin_line_value(coins)


def generate_line_values() -> list[int]:
    """Generate six independent three-coin throws in bottom-to-top order."""
    return [throw_three_coins()[1] for _ in range(6)]


def _hexagram(lines: list[Polarity]) -> Hexagram:
    lower_index, lower_name = TRIGRAMS[tuple(lines[:3])]
    upper_index, upper_name = TRIGRAMS[tuple(lines[3:])]
    number = HEXAGRAM_NUMBERS[lower_index][upper_index]
    return {
        "number": number,
        "name": HEXAGRAM_NAMES[number - 1],
        "lines": lines,
        "lower_trigram": lower_name,
        "upper_trigram": upper_name,
    }


def _judgment(number: int) -> str:
    return f"{number:02d}:judgment"


def _line(number: int, position: int) -> str:
    return f"{number:02d}:line:{position}"


def _statement_keys(primary: int, relating: int | None, changing: list[int]) -> list[str]:
    count = len(changing)
    if count == 0:
        return [_judgment(primary)]
    if count == 1:
        return [_line(primary, changing[0])]
    if count == 2:
        return [_line(primary, position) for position in reversed(changing)]

    assert relating is not None
    if count == 3:
        numbers = (primary, relating) if 1 in changing else (relating, primary)
        return [_judgment(number) for number in numbers]
    if count in (4, 5):
        stationary = [position for position in range(1, 7) if position not in changing]
        return [_line(relating, position) for position in stationary]
    if primary == 1:
        return ["01:special:yong9"]
    if primary == 2:
        return ["02:special:yong6"]
    return [_judgment(relating)]


def calculate_three_coins(line_values: Sequence[int]) -> DivinationResult:
    """Calculate a result from six fixed line values, without random throws."""
    values = _validated_values(line_values, 6, (6, 7, 8, 9))
    states = [LINE_STATES[value] for value in values]
    primary = _hexagram([original for original, _ in states])
    changing = [position for position, (original, changed) in enumerate(states, 1)
                if original != changed]
    relating = _hexagram([changed for _, changed in states]) if changing else None
    keys = _statement_keys(primary["number"], relating["number"] if relating else None, changing)
    if len(keys) == 2:
        statements: list[Statement] = [
            {"key": keys[0], "priority": "main"},
            {"key": keys[1], "priority": "secondary"},
        ]
    else:
        statements = [{"key": keys[0], "priority": None}]
    return {
        "method": THREE_COINS,
        "line_values": values,
        "primary_hexagram": primary,
        "relating_hexagram": relating,
        "changing_lines": changing,
        "selected_statements": statements,
    }


def divine(
    method: str = THREE_COINS,
    line_values: Sequence[int] | None = None,
) -> DivinationResult:
    """Run the selected method, optionally using predetermined line values."""
    if method != THREE_COINS:
        raise ValueError(f"Unsupported divination method: {method!r}")
    values = generate_line_values() if line_values is None else line_values
    return calculate_three_coins(values)
