"""Reproduce the comparison of source readings and the agreed priority rule."""

import argparse
import csv
from collections import Counter
from pathlib import Path


GRID = [
    2, 24, 7, 19, 15, 36, 46, 11,
    16, 51, 40, 54, 62, 55, 32, 34,
    8, 3, 29, 60, 39, 63, 48, 5,
    45, 17, 47, 58, 31, 49, 28, 43,
    23, 27, 4, 41, 52, 22, 18, 26,
    35, 21, 64, 38, 56, 30, 50, 14,
    20, 42, 59, 61, 53, 37, 57, 9,
    12, 25, 6, 10, 33, 13, 44, 1,
]
BITS = {number: bits for bits, number in enumerate(GRID)}
PATH = Path(__file__).with_name("facsimile_readings.tsv")


def load_readings():
    with PATH.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert len(rows) == 2048
    numeric = (
        "scheme", "slot", "page", "half", "column", "row", "entry",
        "text_glyph", "text_name", "image_glyph_auto", "image_glyph_reviewed",
    )
    for row in rows:
        for field in numeric:
            row[field] = int(row[field]) if row[field] else None
    return rows


def compare(rows, channel, mode, show_all=False):
    counts = Counter()
    sources = set()
    for scheme in range(1, 33):
        cells = sorted(
            (row for row in rows if row["scheme"] == scheme),
            key=lambda row: row["slot"],
        )
        assert [row["slot"] for row in cells] == list(range(1, 65))
        entries = [row for row in cells if row["entry"] is not None]
        assert [row["entry"] for row in entries] == list(range(1, len(entries) + 1))
        assert BITS[cells[0]["text_name"]] ^ BITS[cells[-1]["text_name"]] == 63
        for reverse in (False, True):
            source = cells[-1 if reverse else 0]["text_name"]
            assert source not in sources
            sources.add(source)
            for target in GRID:
                mask = BITS[source] ^ BITS[target]
                if mask.bit_count() != 3:
                    continue
                expected_priority = bool(mask & 1)

                def original_priority(row):
                    if mode == "physical":
                        index = 65 - row["slot"] if reverse else row["slot"]
                    else:
                        index = len(entries) + 1 - row["entry"] if reverse else row["entry"]
                    return index <= 32

                found = [row for row in entries if row[channel] == target]
                sides = {original_priority(row) for row in found}
                uncertain = [
                    row for row in entries
                    if row[channel] is None
                    and target in (row["text_glyph"], row["image_glyph_auto"])
                ]
                if uncertain and (not sides or any(original_priority(row) not in sides for row in uncertain)):
                    status = "uncertain"
                elif not sides:
                    status = "missing"
                elif len(sides) > 1:
                    status = "ambiguous"
                elif expected_priority not in sides:
                    status = "opposite"
                else:
                    status = "ok"
                counts[status] += 1
                if show_all or status != "ok":
                    locators = [(row["page"], row["half"], row["column"], row["row"]) for row in found]
                    print(channel, mode, scheme, "-" if reverse else "+", source, target, status, locators)
    assert len(sources) == 64
    assert sum(counts.values()) == 1280
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Print all 1280 comparisons for each mode")
    args = parser.parse_args()
    readings = load_readings()
    print("Physical cells:", len(readings))
    print("Image statuses:", dict(Counter(row["image_status"] for row in readings)))
    for field in ("text_name", "image_glyph_reviewed"):
        for coordinate_mode in ("sequential", "physical"):
            result = compare(readings, field, coordinate_mode, args.all)
            print("TOTAL", field, coordinate_mode, dict(result))
