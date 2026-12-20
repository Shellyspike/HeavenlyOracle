"""Extract six-line signs from the 1280-pixel Commons facsimile thumbnails.

Requires NumPy and Pillow. The input directory contains page723.jpg through
page741.jpg. Rectangle bounds are measurements of those images. There is no
hexagram order or divination rule in this recognition step.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


FRAMES = {
    723: [(971, 1713)],
    724: [(138, 881), (939, 1694)],
    725: [(151, 908), (951, 1704)],
    726: [(130, 881), (933, 1687)],
    727: [(149, 904), (950, 1701)],
    728: [(59, 813), (861, 1615)],
    729: [(144, 896), (945, 1693)],
    730: [(92, 844), (895, 1651)],
    731: [(139, 889), (941, 1691)],
    732: [(122, 869), (925, 1676)],
    733: [(142, 890), (946, 1691)],
    734: [(125, 871), (928, 1679)],
    735: [(149, 897), (947, 1700)],
    736: [(83, 838), (885, 1640)],
    737: [(149, 898), (950, 1700)],
    738: [(125, 877), (926, 1680)],
    739: [(157, 911), (954, 1703)],
    740: [(132, 877), (938, 1681)],
    741: [(115, 873)],
}


def horizontal_bounds(pixels, y):
    support = pixels[max(0, y - 8):y + 12].sum(0)
    dark_columns = np.where(support >= 2)[0]
    return np.percentile(dark_columns, [0.5, 99.5])


def read_cell(pixels, center_x, center_y, narrow):
    top = int(center_y) - 18
    area = pixels[top:top + 97]
    best_score = -99
    best_rows = None
    width = 17 if narrow else 20
    for offset in (-8, -4, 0, 4, 8):
        x = int(center_x) + offset
        left = area[:, x - width:x - 4].sum(1)
        right = area[:, x + 4:x + width].sum(1)
        support = np.minimum(left, right) / (width - 4)
        smoothed = np.maximum.reduce([np.roll(support, k) for k in (-2, -1, 0, 1, 2)])
        for pitch in (9, 9.5, 10, 10.5):
            trial = np.arange(5, 37)[:, None] + np.rint(np.arange(6) * pitch).astype(int)
            strength = smoothed[trial]
            valleys = support[trial[:, :-1] + int(pitch // 2)]
            scores = strength.mean(1) * 0.52 + strength.min(1) * 0.48 - valleys.mean(1) * 0.30
            index = int(np.argmax(scores))
            if scores[index] > best_score:
                best_score = float(scores[index])
                best_rows = [
                    int(y + np.argmax(support[y - 2:y + 3]) - 2)
                    for y in trial[index]
                ]
    if best_score < 0.50:
        return None

    gaps = []
    for y in best_rows:
        stripe = pixels[top + y - 2:top + y + 3, int(center_x) - 16:int(center_x) + 17].max(0)
        white = np.where(~stripe)[0]
        runs = np.split(white, np.where(np.diff(white) > 1)[0] + 1)
        internal = [len(run) for run in runs if len(run) and run[0] > 0 and run[-1] < len(stripe) - 1]
        gaps.append(max(internal, default=0))
    # Top-to-bottom representation, with the bottom line in the least
    # significant bit. A gap of at least two pixels is a broken line.
    bits = int("".join(str(int(gap < 2)) for gap in gaps), 2)
    return {"bits": bits, "score": round(best_score, 3), "gaps": gaps}


def recognize(directory):
    result = []
    for page, frames in FRAMES.items():
        pixels = np.array(Image.open(directory / f"page{page}.jpg").convert("L")) < 128
        for top, bottom in frames:
            upper = horizontal_bounds(pixels, top)
            lower = horizontal_bounds(pixels, bottom)
            for edge in (0, 1):
                if abs(lower[edge] - upper[edge]) > 25:
                    lower[edge] = upper[edge]
            for column in range(16):
                for row in range(6):
                    center_y = top + 15 + 121 * row
                    left, right = upper + (lower - upper) * (center_y - top) / (bottom - top)
                    width = (right - left - 40) / 16
                    if column < 8:
                        center_x = right - (column + 0.5) * width
                    else:
                        center_x = left + (15 - column + 0.5) * width
                    reading = read_cell(pixels, center_x, center_y, page in (723, 724))
                    if reading is not None:
                        result.append({
                            "page": page, "half": 2 if top > 800 else 1,
                            "column": column + 1, "row": row + 1, **reading,
                        })
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(recognize(args.directory), ensure_ascii=False))
