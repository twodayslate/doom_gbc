"""Plan sector-safe samples, then trace and classify changing sightlines."""

import sys
from collections import Counter
import numpy as np
from project import OUT, trace, m, lines
from extend_grid import EXTENDED

DOORS = [i for i, s in enumerate(m.native) if s[3] & 1]


def aperture(i):
    neighbors = {
        int(b if a == i else a) for a, b in lines()[4:6].T if a != b and i in (a, b)
    }
    return min(m.native[j][1] for j in neighbors) - 1


HEIGHTS = [aperture(i) for i in DOORS]
DIRECTORY = np.unique(np.argwhere(m.grid != 255) // 8, axis=0)
CELLS = np.argwhere(m.grid != 255)


def pos_grid(trim):
    old = np.zeros_like(m.grid, dtype=bool)
    dense = old.copy()
    for _, x, y, w, h in EXTENDED:
        i, j = x // 16, y // 16
        old[j : j + h, i : i + w] = True
        # Keep the center of the previously dense areas at 8 units.
        a, b = min(trim, (w - 1) // 2), min(trim, (h - 1) // 2)
        dense[j + b : j + h - b, i + a : i + w - a] = True
    if trim >= 3:
        # Spend the same budget on connected strips through the two halls,
        # including both sides of the crossing. Sampling density only.
        for x, y, w, h in (
            (864, 1216, 24, 2),
            (864, 1200, 6, 4),
            (1152, 1200, 6, 4),
            (1840, 1088, 2, 35),
            (1920, 1216, 14, 2),
            (2080, 512, 13, 2),
            (2368, 480, 28, 2),
            (3648, 1264, 14, 2),
        ):
            dense[y // 16 : y // 16 + h, x // 16 : x // 16 + w] = True
    # In broad east/west passages split the block along the travel
    # axis. This needs one more sample instead of three. The directory
    # handles the sharing without additional runtime branching.
    east = np.zeros_like(dense)
    for x, y, w, h in (
        (160, 1344, 20, 3),
        (160, 992, 20, 1),
        (1504, 1408, 20, 2),
        (1504, 960, 20, 1),
        (1728, 1216, 12, 2),
        (2304, 1248, 38, 2),
        (2880, 1408, 20, 2),
        (2496, 416, 24, 2),
        (3520, 2240, 18, 1),
        (3520, 2432, 18, 1),
    ):
        east[y // 16 : y // 16 + h * 2, x // 16 : x // 16 + w * 2] = True
    table = {}
    for r, c in CELLS.tolist():
        s = int(m.grid[r, c])
        if dense[r, c] and m.open[r, c]:
            key = (c, r, s, 8)
        elif old[r, c] or s in DOORS:
            key = (c, r, s, 16)
        else:
            # The fourth element also distinguishes single-axis groups.
            key = (c, r // 2, s, 0) if east[r, c] else (c // 2, r // 2, s, 32)
        table.setdefault(key, []).append((r, c))
    points = []
    addresses = []
    for (x, y, s, n), cells in table.items():
        addresses.append((len(points), n, cells))
        if n == 8:
            points.extend(
                (16 * x + dx, 16 * y + dy, s) for dy in (4, 12) for dx in (4, 12)
            )
        else:
            # At a corner the average may land in a different sector.
            # Use the nearest member cell when the center straddles a wall.
            rr, cc = np.array(cells).mean(0)
            px, py = int(16 * cc + 8), int(16 * rr + 8)
            if (py // 16, px // 16) not in cells:
                r, c = min(cells, key=lambda rc: (rc[0] - rr) ** 2 + (rc[1] - cc) ** 2)
                px, py = 16 * c + 8, 16 * r + 8
            points.append((px, py, s))
    return np.array(points), addresses


def sectors(mask):
    sec = m.sectors.copy()
    for k, i in enumerate(DOORS):
        if (mask >> k) & 1:
            sec[i] = (sec[i][0], 8 * HEIGHTS[k], *sec[i][2:])
    return sec


def project(points, mask, level=None):
    sec = sectors(mask)
    if level is not None:
        i = DOORS[mask.bit_length() - 1]
        sec[i] = (sec[i][0], 8 * (m.native[i][0] + level), *sec[i][2:])
    bits = np.zeros(256, "u1")
    bits[DOORS] = [1, 2, 4, 8]
    marks = []
    buffers = []
    for k in range(0, len(points), 12):
        pos = points[k : k + 12]
        seen = bits[pos[:, 2]].copy()

        def watch(idx, active, front, back):
            tag = (bits[front[idx]] | bits[back[idx]]) * active
            seen[:] |= np.bitwise_or.reduce(tag.reshape(len(pos), 512), axis=1)

        buffers.append(trace(pos, sectors=sec, watch=watch))
        marks.append(seen)
    traced = dict(
        zip(
            ("image", "depth", "cap", "foot", "lip"), map(np.concatenate, zip(*buffers))
        )
    )
    return traced, np.concatenate(marks)


def plan(trim):
    points, groups = pos_grid(trim)
    data, mask = project(points, 0)
    print(len(points), "base poses", Counter(mask.tolist()), flush=True)
    opened = []
    changes = []
    for j in range(4):
        flag = 1 << j
        take = np.flatnonzero((mask & flag) != 0)
        if not len(take):
            continue
        extra, seen = project(points[take], flag)
        print(DOORS[j], len(take), Counter(seen.tolist()), flush=True)
        opened.append(extra)
        changes.extend((i, flag, int(s)) for i, s in zip(take, seen))
    finish(data, points, mask, changes, trim, opened)


def finish(data, points, mask, changes, trim, opened):
    parts = list(opened)
    variants = [(*ch, 8) for ch in changes]
    # The game uses eight discrete opening heights per shutter.
    for k, d in enumerate(DOORS):
        assert HEIGHTS[k] - m.native[d][0] == 8
        xy = np.argwhere(m.grid == d)[:, ::-1] * 16 + 8
        near = np.min(
            np.linalg.norm(points[:, None, :2] - xy[None, :, :], axis=2), axis=1
        )
        rows = np.flatnonzero((near <= 84) & (mask == 1 << k))
        for h in range(1, 8):
            frame, watched = project(points[rows], 1 << k, h)
            parts.append(frame)
            variants.extend((j, 1 << k, int(w), h) for j, w in zip(rows, watched))
    np.savez(
        OUT / "world-rays.npz",
        points=points,
        mask=mask,
        changes=variants,
        trim=trim,
        **{key: np.concatenate([data[key]] + [v[key] for v in parts]) for key in data},
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        plan(int(sys.argv[1]))
    else:
        print(len(CELLS), len(DIRECTORY), "directory pages")
        for i in range(6):
            p, a = pos_grid(i)
            print(i, len(p), Counter(j for _, j, _ in a))
