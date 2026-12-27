"""Compile map-wide sector panoramas. No recorded cameras enter the grid."""

from collections import defaultdict
import math
from pathlib import Path
import re
import struct

import numpy as np

from banks90 import BANKS, PAGE
from measure90 import WAD
from test_episode_consistency import Mission, Wad

ROOT = Path("build/shared-v90/grid")
SOURCE = ROOT.parent / "single/single.gbc"
CROSSINGS = BANKS[11:-1]  # Keep bank 118 for the Relay writer.
SIGHT = Path("plugins/phobos/engine/include/sight_portals.inc")
RANGE = 944
RADIUS = 272


def level():
    m = Mission(SOURCE.read_bytes(), Wad(WAD), 1)
    assert m.grid.shape == (184, 296) and np.count_nonzero(m.grid != 255) == 17312
    return m


def optical(m):
    # These are the same opening substitutions as sight_portals.c. Keep
    # collision on the original grid. Each ray continues through every
    # operable door, including a second one behind the first.
    g = m.grid.copy()
    code = SIGHT.read_text()
    n = int(re.search(r"starts\[\]=\{0,(\d+)", code)[1])
    for r, c, s in re.findall(r"{(\d+),(\d+),(\d+)}", code)[:n]:
        g[int(r), int(c)] = int(s)
    return g.tolist()


def cameras(m, fine=0):
    # Glide-style spatial sharing is confined to one sector. Disconnected
    # corners never share a camera. Split partial blocks first.
    table = defaultdict(list)
    opt = np.asarray(optical(m))
    for r, c in np.argwhere(opt != 255).tolist():
        table[r // 2, c // 2, int(opt[r, c])].append((r, c))
    groups = []
    for (_, _, s), cells in table.items():
        n = len(cells)
        if (
            n == 2
            and cells[0][0] != cells[1][0]
            and cells[0][1] != cells[1][1]
            or (fine and n <= fine)
        ):
            groups.extend((s, [p]) for p in cells)
        else:
            groups.append((s, cells))
    for s, cells in sorted(
        groups, key=lambda p: (p[1][0][0] // 8, p[1][0][1] // 8, p[1][0])
    ):
        y, x = (sum(16 * p[i] + 8 for p in cells) // len(cells) for i in (0, 1))
        if (y // 16, x // 16) not in cells:
            r, c = min(
                cells, key=lambda p: (p[0] * 16 + 8 - y) ** 2 + (p[1] * 16 + 8 - x) ** 2
            )
            x, y = c * 16 + 8, r * 16 + 8
        assert int(opt[y // 16, x // 16]) == s
        yield x, y, s, cells


def paths(g, X, Y, directions=64):
    # The tiny positive bias breaks ties at grid corners. Keep it fixed in
    # radians so each even 128-way ray follows its original 64-way path.
    angles = (
        (i + 0.00005 * directions / 64) * math.tau / directions
        for i in range(directions)
    )
    return trace_angles(g, X, Y, angles)


def trace_angles(g, X, Y, angles):
    # A plane is an absolute grid coordinate, wrapped at 128 cells. Bit 0
    # of byte 0 stores the axis. 126 is the far limit, 127 a solid face.
    # Wrapped distances are unambiguous inside the 59-cell trace radius.
    z = g[Y // 16][X // 16]
    rays = []
    for rad in angles:
        dx = math.cos(rad)
        dy = math.sin(rad)
        x = X // 16
        y = Y // 16
        s = z
        tx = (16 * (x + (dx > 0)) - X) / dx
        ty = (16 * (y + (dy > 0)) - Y) / dy
        sx = 1 if dx > 0 else -1
        sy = 1 if dy > 0 else -1
        ax = 16 / abs(dx)
        ay = 16 / abs(dy)
        path = bytearray()
        while True:
            if tx < ty:
                x += sx
                w = 2 * (x + (dx < 0))
                d = tx
                tx += ax
            else:
                y += sy
                w = 2 * (y + (dy < 0)) + 1
                d = ty
                ty += ay
            if d >= RANGE:
                path.extend((0, 126))
                break
            v = g[y][x] if 0 <= y < len(g) and 0 <= x < len(g[0]) else 255
            if v == s:
                continue
            path.extend((w & 255, v & 127))
            if v == 255:
                break
            s = v
        assert 0 < len(path) <= 128
        rays.append(bytes(path))
    return rays


def pack(m, fine=0):
    g = optical(m)
    # Pointer tables grow up, two-byte crossing streams grow down. Identical
    # tails are shared within a bank without a second indirection at runtime.
    banks = {}
    directory = np.zeros((*m.grid.shape, 4), "u1")
    pools = iter(CROSSINGS)
    bank = next(pools)
    pool = bytearray(PAGE)
    count = 0
    top = PAGE
    memo = {}
    stats = []

    def finish():
        stats.append(
            dict(
                bank=bank,
                cameras=count,
                pointers=count * 128,
                streams=PAGE - top,
                unused=top - count * 128,
            )
        )
        banks[bank] = bytes(pool)

    for x, y, s, cells in cameras(m, fine):
        rays = paths(g, x, y)
        streams = sorted(set(rays), key=lambda b: (-len(b), b))
        while True:
            added = {}
            end = top
            for b in streams:
                if b in memo or b in added:
                    continue
                end -= len(b)
                for j in range(0, len(b), 2):
                    added.setdefault(b[j:], end + j + PAGE)
            if end >= (count + 1) * 128:
                break
            finish()
            bank = next(pools)
            pool = bytearray(PAGE)
            count = 0
            top = PAGE
            memo = {}
        for b in streams:
            if b in memo:
                continue
            i = added[b] - PAGE
            pool[i : i + len(b)] = b
        top = end
        memo.update(added)
        struct.pack_into("<64H", pool, count * 128, *(memo[r] for r in rays))
        for r, c in cells:
            directory[r, c] = bank, count, x % 256, y % 256
        count += 1
    finish()
    assert np.array_equal(directory[:, :, 0] > 0, np.array(g) != 255)
    head = bytearray(37 * 23 * 2)
    pages = bytearray()
    for r in range(23):
        for c in range(37):
            block = directory[r * 8 : r * 8 + 8, c * 8 : c * 8 + 8]
            if block.any():
                idx = len(pages) // 256
                struct.pack_into(
                    "BB", head, (37 * r + c) * 2, 25 + idx // 64, 64 + idx % 64
                )
                pages += block.tobytes()
    assert len(pages) == 372 * 256
    for bank in range(25, 31):
        j = (bank - 25) * PAGE
        banks[bank] = bytes(pages[j : j + PAGE])
    return banks, head, stats, directory


def phase(radius):
    # Same angular reprojection as Glide with 5 offsets per axis.
    return bytes(
        2
        * (
            round(
                math.atan2(
                    y + radius * math.sin(i * math.tau / 256),
                    x + radius * math.cos(i * math.tau / 256),
                )
                * 32
                / math.pi
                + 1e-10
            )
            % 64
        )
        for y in (-16, -8, 0, 8, 16)
        for x in (-16, -8, 0, 8, 16)
        for i in range(256)
    )


def projection():
    # Each bank holds 16 bearings and both plane orientations. Depth is in
    # units of four. The wall texture coordinate wraps after 256 units.
    banks = {}
    for bank in range(21, 25):
        data = bytearray()
        for angle in range((bank - 21) * 16, (bank - 20) * 16):
            for a in (angle, 64 - angle):
                sec = 1 / max(math.cos(a * math.pi / 128), 1e-8)
                slope = math.tan(a * math.pi / 128)
                dep = bytes(min(255, max(1, round(t * sec))) for t in range(256))
                tan = bytes(round(t * 4 * slope) % 256 for t in range(256))
                data += dep + tan
        assert len(data) == PAGE
        banks[bank] = bytes(data)
    return banks


if __name__ == "__main__":
    import sys

    for a in sys.argv[1:] or ["0"]:
        banks, head, stats, dr = pack(level(), int(a))
        print(
            a,
            len(stats),
            len(CROSSINGS),
            sum(i["cameras"] for i in stats),
            sum(i["streams"] for i in stats),
            flush=True,
        )
