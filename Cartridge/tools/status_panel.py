"""Author the play HUD as native 2bpp tile rows. Run from Cartridge.

A column is eight pixels wide. The red counters share the world's signal
palette, the strip below is steel, and the 4x4 portrait is streamed from
the project's existing damage and gaze frames. No raster interrupt needed.
"""

from pathlib import Path
import re

INC = Path(__file__).resolve().parents[1] / "plugins/phobos/engine/include"
# One slot per weapon, in the same order as Select.
ARM_BASE = 196
CHARS = {
    "A": (2, 5, 7, 5, 5),
    "B": (6, 5, 6, 5, 6),
    "C": (7, 4, 4, 4, 7),
    "D": (6, 5, 5, 5, 6),
    "E": (7, 4, 6, 4, 7),
    "H": (5, 5, 7, 5, 5),
    "I": (7, 2, 2, 2, 7),
    "K": (5, 5, 6, 5, 5),
    "L": (4, 4, 4, 4, 7),
    "M": (5, 7, 7, 5, 5),
    "N": (5, 7, 7, 7, 5),
    "O": (7, 5, 5, 5, 7),
    "P": (6, 5, 6, 4, 4),
    "R": (6, 5, 6, 5, 5),
    "S": (7, 4, 7, 1, 7),
    "T": (7, 2, 2, 2, 2),
    "U": (5, 5, 5, 5, 7),
    "X": (5, 5, 2, 5, 5),
    "Y": (5, 5, 2, 2, 2),
    "1": (2, 6, 2, 2, 7),
    "2": (7, 1, 7, 4, 7),
    "3": (7, 1, 7, 1, 7),
    "4": (5, 5, 7, 1, 1),
    "5": (7, 4, 7, 1, 7),
    "6": (7, 4, 7, 5, 7),
}
# Six-pixel stems, drawn at full height for the LCD. Bit 5 is leftmost.
DIGITS = (
    (30, 63, 51, 51, 51, 51, 51, 51, 51, 51, 63, 30),
    (12, 28, 60, 12, 12, 12, 12, 12, 12, 12, 63, 63),
    (30, 63, 51, 3, 3, 7, 14, 28, 56, 48, 63, 63),
    (30, 63, 51, 3, 3, 7, 14, 3, 3, 51, 63, 30),
    (6, 14, 14, 30, 22, 54, 54, 63, 63, 6, 6, 6),
    (63, 63, 48, 48, 48, 63, 31, 3, 3, 51, 63, 30),
    (30, 63, 51, 48, 48, 30, 63, 51, 51, 51, 63, 30),
    (63, 63, 3, 3, 6, 6, 12, 12, 24, 24, 24, 24),
    (30, 63, 51, 51, 51, 30, 63, 51, 51, 51, 63, 30),
    (30, 63, 51, 51, 51, 63, 31, 3, 3, 51, 63, 30),
    (0,) * 12,
)


def plate(w, h, c=1):
    return [[c] * w for _ in range(h)]


def tiles(p):
    """Split an integer canvas in tile reading order, low plane first."""
    assert len(p) % 8 == len(p[0]) % 8 == 0
    for y in range(0, len(p), 8):
        for x in range(0, len(p[0]), 8):
            yield bytes(
                sum(((p[y + r][x + c] >> b) & 1) << (7 - c) for c in range(8))
                for r in range(8)
                for b in range(2)
            )


def text(p, s, y, fg=3, shadow=0, x=None, width=3):
    stride = width + 1
    if x is None:
        x = (len(p[0]) - stride * len(s) + 1) // 2
    columns = (0, 1, 1, 2) if width == 4 else (0, 1, 2)
    for ch in s:
        for row, mask in enumerate(CHARS[ch]):
            for i, k in enumerate(columns):
                if mask & (4 >> k):
                    if shadow is not None:
                        p[y + row + 1][x + i + 1] = shadow
                    p[y + row][x + i] = fg
        x += stride


def numeral(pattern):
    p = plate(8, 16)
    p[0] = [0] * 8
    p[1] = [0] * 8
    for y, mask in enumerate(pattern, 3):
        for x in range(6):
            if mask & (32 >> x):
                p[y + 1][x + 2] = 0
                p[y + 1][x + 1] = 0
                p[y][x + 1] = 3
    if pattern[5] == 30:
        p[8][6:8] = [0, 0]
    if pattern[5] == 63:
        p[8][7] = 0
    return p


def percent():
    p = plate(8, 16)
    p[0] = [0] * 8
    p[1] = [0] * 8
    for y, mask in enumerate((48, 72, 72, 50, 4, 8, 8, 16, 44, 18, 18, 12), 3):
        for x in range(7):
            if mask & (64 >> x):
                p[y + 1][x + 1] = 0
                p[y][x] = 3
    for y in range(16):
        p[y][7] = 0
    return p


def panel(w, label):
    p = plate(w, 8)
    for y in range(8):
        p[y][0] = 2
        p[y][-1] = 0
    p[0][1:-1] = [0] * (w - 2)
    p[1][1:-1] = [2] * (w - 2)
    text(p, label, 2, width=4)
    return p


def sill(w):
    p = plate(w, 8)
    for y in range(1, 6):
        p[y][0] = 2
        p[y][-1] = 0
    p[1][1:-1] = [2] * (w - 2)
    for x in (3, w - 5):
        p[3][x : x + 2] = [2, 0]
        p[4][x : x + 2] = [0, 0]
        p[5][x : x + 2] = [1, 2]
    p[3][8:-8] = [0] * (w - 16)
    p[4][8:-8] = [2] * (w - 16)
    p[6] = [0] * w
    p[7] = [0] * w
    return p


def arms():
    p = plate(24, 24)
    p[0] = [0] * 24
    p[1] = [2] * 24
    text(p, "ARMS", 2, width=4)
    for i in range(6):
        x, y = i % 3 * 8, 8 + i // 3 * 8
        for j in range(1, 7):
            p[y + j][x + 1 : x + 7] = [0] * 6
        p[y + 7][x + 1 : x + 7] = [2] * 6
        text(p, str(i + 1), y + 1, 2, None, x + 2)
    return p


def interaction_tiles():
    frames = []
    for label in ("OPEN", "USE", "EXIT", "LOCKED"):
        p = plate(24, 24, 0)
        p[1] = p[22] = [2] * 24
        if label == "LOCKED":
            for i in range(4, 9):
                p[i][9] = p[i][14] = 3
            p[3][10:14] = [3] * 4
            for i in range(8, 13):
                p[i][7:17] = [2] * 10
            for i in (9, 10, 11):
                p[i][11:13] = [0, 0]
        else:
            for i in range(3, 13):
                p[i][7:17] = [2] * 10
            for i in range(4, 12):
                p[i][8:16] = [3] * 8
            text(p, "B", 5, 0, None, width=4)
        text(p, label, 15, 3, None, width=4 if len(label) < 6 else 3)
        frames.append(b"".join(tiles(p)))
    return frames


def key(held):
    p = plate(16, 8)
    p[0] = [0] * 16
    for y in range(1, 7):
        p[y][1:15] = [0] * 14
    p[7][1:15] = [2] * 14
    if not held:
        for row in p:
            row[8:] = row[:8]
    if held:
        for y in (1, 2, 4, 5, 6):
            p[y][2:14] = [3 if y < 3 else 2] * 12
        p[5][4:7] = [0] * 3
        p[5][11] = 3
    return p


def line(data):
    return "{" + ",".join(map(str, data)) + "}"


def generate():
    # The dynamic plane renderer owns its IDs even when no floor is visible.
    ids = (
        (INC / "plane_pool.inc")
        .read_text()
        .split("plane_pool_ids[32] = {")[1]
        .split("}")[0]
    )
    reserved = set(map(int, re.findall(r"\d+", ids))) | {163}
    free = iter(
        sorted(set(range(144, 224)) - reserved - set(range(ARM_BASE, ARM_BASE + 9)))
    )
    table = {}

    def index(pattern):
        if pattern not in table:
            table[pattern] = next(free)
        return table[pattern]

    def add(p):
        return [index(tile) for tile in tiles(p)]

    digits = [add(numeral(d)) for d in DIGITS]
    caps = []
    for slot in (10, 1, 2):
        first = numeral(DIGITS[slot])
        # Reserve a full gutter between adjacent three-digit readings.
        # At 100 and 200, fit the leading digit to five columns.
        for row in first:
            row[:] = [0, 0, 1, row[1], row[2], row[4], row[5], row[6]]
        if slot == 1:
            for y in range(3, 15):
                first[y][3:] = [1, 1, 3, 3, 0]
            first[4][4] = first[5][4] = first[5][3] = 3
            first[13][4] = first[14][4] = first[13][7] = first[14][7] = 3
        for row in first[:2]:
            row[:3] = [0, 0, 0]
        caps.append(add(first))
    percent_ids = add(percent())
    screen = [0] * 80
    shades = [0] * 80

    def put(x, y, which, palette=0):
        for i, v in enumerate(which):
            screen[y * 20 + x + i] = v
            shades[y * 20 + x + i] = palette

    for col, w, label in ((0, 3, "AMMO"), (3, 4, "HEALTH"), (14, 4, "ARMOR")):
        for y in range(2):
            put(col, y, [digits[10][y]] * 3, 4)
            if w == 4:
                put(col + 3, y, [percent_ids[y]])
        put(col, 2, add(panel(8 * w, label)))
        put(col, 3, add(sill(8 * w)))
    for y in range(4):
        put(10, y, range(32 + 4 * y, 36 + 4 * y), 7)
    for y in range(3):
        put(7, y, range(ARM_BASE + 3 * y, ARM_BASE + 3 * y + 3))
    put(7, 3, add(sill(24)))
    empty, full = [add(key(v)) for v in (0, 1)]
    for y in range(3):
        put(18, y, empty)
    p = plate(16, 8)
    text(p, "KEYS", 1, 3, 0)
    p[7] = [0] * 16
    put(18, 3, add(p))
    assert not reserved.intersection(
        set(table.values()) | set(range(ARM_BASE, ARM_BASE + 9))
    )
    assert not reserved.intersection(screen)
    assert len(set(screen)) > 30
    data = [
        "/* Generated by tools/status_panel.py. Bank one, 8x8 patterns. */",
        f"#define HUD_ARMS_ADDR 0x{0x8000 + 16 * ARM_BASE:04x}u",
        "static const uint8_t plate_map[80]=" + line(screen) + ";",
        "static const uint8_t plate_ink[80]=" + line(shades) + ";",
        "static const uint8_t plate_tiles[]=" + line(table.values()) + ";",
        "static const uint8_t plate_patterns[][16]={\n"
        + ",\n".join(map(line, table))
        + "};",
        "static const uint8_t plate_digits[11][2]={"
        + ",".join(map(line, digits))
        + "};",
        "static const uint8_t plate_caps[3][2]={" + ",".join(map(line, caps)) + "};",
        "static const uint8_t key_slots[2][2]={"
        + line(empty)
        + ","
        + line(full)
        + "};",
        "static const uint8_t arms_panel[144]=" + line(b"".join(tiles(arms()))) + ";",
        "static const uint8_t use_panels[4][144]={\n"
        + ",\n".join(map(line, interaction_tiles()))
        + "};",
    ]
    return "\n".join(data) + "\n"


if __name__ == "__main__":
    (INC / "status_panel.inc").write_text(generate())
