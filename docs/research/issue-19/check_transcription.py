import sys
import re
from itertools import combinations
from collections import Counter

names = (
    "乾 坤 屯 蒙 需 訟 師 比 小畜 履 泰 否 同人 大有 謙 豫 "
    "隨 蠱 臨 觀 噬嗑 賁 剝 復 無妄 大畜 頤 大過 坎 離 咸 恒 "
    "遯 大壯 晉 明夷 家人 睽 蹇 解 損 益 夬 姤 萃 升 困 井 "
    "革 鼎 震 艮 漸 歸妹 豐 旅 巽 兌 渙 節 中孚 小過 既濟 未濟"
).split()

num = {s: i for i, s in enumerate(names, 1)}
glyph = lambda n: chr(0x4DBF + n)
label = lambda n: f"{n}{glyph(n)}{names[n-1]}"

# Строки — верхняя триграмма, столбцы — нижняя.
# Порядок 坤震坎兌艮離巽乾.
grid = [
     2,24, 7,19,15,36,46,11,
    16,51,40,54,62,55,32,34,
     8, 3,29,60,39,63,48, 5,
    45,17,47,58,31,49,28,43,
    23,27, 4,41,52,22,18,26,
    35,21,64,38,56,30,50,14,
    20,42,59,61,53,37,57, 9,
    12,25, 6,10,33,13,44, 1
]
bits = {n: b for b, n in enumerate(grid)}

masks = [
    sum(1 << j for j in c)
    for k in range(7)
    for c in combinations(range(6), k)
]

starts = [
     1,44,13,10, 9,14,43,33,
     6,57,50,28,25,37,30,49,
    38,61,58,26, 5,34,12,53,
    56,31,59,64,47,18,48,32
]

expected = [
    [grid[bits[a] ^ m] for m in masks]
    for a in starts
]

variants = str.maketrans({
    "䝉":"蒙", "頥":"頤", "㢲":"巽",
    "兑":"兌", "兊":"兌", "暌":"睽",
    "剥":"剝", "无":"無", "觧":"解",
    "㤗":"泰", "狀":"壯", "恆":"恒"
})

sign = re.compile(r"[\u4dc0-\u4dff]")
pair = re.compile(r"([\u4dc0-\u4dff])([^\u4dc0-\u4dff]*)")

raw = sys.stdin.read().splitlines()
first = next(
    i for i, s in enumerate(raw)
    if "坤六爻變䷀" in s
)

rows = []
for lineno, line in enumerate(raw[first:], first + 1):
    if "以上三十二圖" in line:
        break
    if sign.search(line):
        rows.append((lineno, line))

assert len(rows) == 32 * 18, len(rows)

def parse_row(d, r, physical, line):
    s = re.sub(r"[〈〉\s]", "", line).translate(variants)

    if d == 1:
        if r == 1:
            s = "䷀乾"
        elif r == 18:
            s = "䷁坤"
        else:
            s = re.sub(r"[乾坤][一二三四五六]爻變", "", s)
            s = s.replace("大䷡壯", "䷡大壯")

    out = []
    for c, (g, name) in enumerate(pair.findall(s), 1):
        if name not in num:
            raise ValueError((d, r, c, physical, g, name))
        out.append((
            ord(g) - 0x4DBF,
            num[name],
            f"{r}.{c}",
            physical
        ))
    return out

diagrams = []
for d in range(1, 33):
    data = []
    for r in range(1, 19):
        physical, line = rows[(d-1)*18 + r-1]
        data.extend(parse_row(d, r, physical, line))
    diagrams.append(data)

print("Длины:", [len(x) for x in diagrams])
print("Всего:", sum(map(len, diagrams)))

all_mismatch = 0
mid_mismatch = 0

for d, data in enumerate(diagrams, 1):
    n = len(data)
    for i, (g, t, loc, line) in enumerate(data, 1):
        if g == t:
            continue
        all_mismatch += 1
        central = 23 <= i <= 42
        mid_mismatch += central
        print("MISMATCH", d, i, n+1-i, loc, line,
              label(g), names[t-1],
              "CENTRAL" if central else "")

print("Несовпадения:", all_mismatch, mid_mismatch)

for channel, title in [(1, "NAME"), (0, "GLYPH")]:
    stats = Counter()
    missing_total = extra_total = 0

    for d, (data, exp) in enumerate(
            zip(diagrams, expected), 1):
        values = [x[channel] for x in data]
        cnt = Counter(values)
        missing = [x for x in exp if cnt[x] == 0]
        duplicates = {
            x: [i for i, y in enumerate(values, 1) if y == x]
            for x in exp if cnt[x] > 1
        }
        missing_total += len(missing)
        extra_total += sum(v-1 for v in cnt.values())

        if missing or duplicates:
            print(title, "INVENTORY", d,
                  "missing", missing, "dup", duplicates)

        for rev in (False, True):
            v = data[::-1] if rev else data
            e = exp[::-1] if rev else exp
            source = e[0]
            direction = "-" if rev else "+"

            for k, target in enumerate(e, 1):
                change = bits[source] ^ bits[target]
                if change.bit_count() != 3:
                    continue

                rule = bool(change & 1)
                assert rule == (k <= 32)

                found = [
                    (i, row[2], row[3])
                    for i, row in enumerate(v, 1)
                    if row[channel] == target
                ]
                sides = {i <= 32 for i, _, _ in found}

                if not sides:
                    status = "missing"
                elif len(sides) > 1:
                    status = "ambiguous"
                elif rule not in sides:
                    status = "opposite"
                else:
                    status = "ok"

                stats[status] += 1
                if status != "ok":
                    print(title, status, d, direction,
                          label(source), "->", label(target),
                          "expected", k,
                          "actual/loc/line", found,
                          "rule", "И" if rule else "П")

    print(title, dict(stats))
    print(title, "missing/extra",
          missing_total, extra_total)
