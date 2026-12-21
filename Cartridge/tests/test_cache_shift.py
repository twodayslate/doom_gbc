"""At live cache rebuilds, check the full physical grid and portal positions.
Use ROM level data for cells and the generated sight list for portal coordinates.
"""

from collections import Counter
import math
import re
import struct
import sys
from pathlib import Path
import numpy as np
from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for
from test_cartridge import position


def check_indexes(g, cx, cy, grid):
    r = g.memory
    total = r[0xC102] + 256 * r[0xC103]
    objects = list(
        struct.iter_unpack("<HHBB", bytes(r[4, 0xD000 : 0xD000 + 6 * total]))
    )
    x, y = position(g)
    active, short, ai, solids, targets = [], [], [], [], []
    for i, (px, py, k, v) in enumerate(objects):
        dist = max(abs(px - x), abs(py - y))
        if k == 255 or dist > 959:
            continue
        active.append(i)
        if k < 6 or 10 <= k <= 12 or k == 20 or dist <= 600:
            short.append(i)
        gx, gy = px // 16 - cx, py // 16 - cy
        if k < 6 and 0 <= gx < 64 and 0 <= gy < 64 and grid[gy, gx] < 254:
            ai.append(i)
        if (k < 6 and v) or (k == 20 and v < 128):
            targets.append(0xD000 + i * 6)
            solids.append(i)
        if k in (21, 27, 39, 40):
            solids.append(i)

    def ids(address, count):
        return (
            list(
                struct.unpack(f"<{count}H", bytes(r[4, address : address + 2 * count]))
            )
            if count
            else []
        )

    na, ns, indexed = struct.unpack("<BBH", bytes(r[4, 0xD8F8:0xD8FC]))
    assert indexed == len(active) == r[0xC271] + 256 * r[0xC272]
    assert active == ids(0xD900, indexed), "active order"
    assert ai == ids(0xDE10, na), "ai"
    assert solids == ids(0xDF00, ns), "solids"
    if indexed <= 192:
        assert targets == ids(0xDB40, r[4, 0xD8FD]), "projectile targets"
    keep = r[4, 0xD8FF]
    if indexed >= 192 or indexed + len(short) > 192:
        assert keep == 255, keep
    else:
        assert short == ids(0xD900 + 2 * indexed, keep), (
            "draw",
            indexed,
            keep,
            len(short),
        )
    return indexed


def check(rom):
    data = rom.read_bytes()
    symbols = symbols_for(rom)
    end = symbols["_cache_masked_faces"]
    portals = Path("plugins/phobos/engine/include/sight_portals.inc").read_text()
    starts = list(
        map(int, re.findall(r"\d+", portals.split("[]={", 1)[1].split("}")[0]))
    )
    cells = [tuple(map(int, p)) for p in re.findall(r"\{(\d+),(\d+),(\d+)\}", portals)]
    assert len(cells) == starts[-1]
    wad = Wad(Path("build/optimization-lab/round4/geometry-fixture.wad"))
    changes = Counter()
    sizes = Counter()
    samples = windows = 0
    for n in range(1, 10):
        m = Mission(data, wad, n)
        h, w = m.grid.shape
        i, _, x, y, _ = encounter(m)
        tx, ty = m.actors[i][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        c = Camera(data, m, n, sound=True, readiness_refreshes=900)
        g = c.gb
        r = g.memory
        failures = []

        def inspect(_):
            nonlocal old, samples, windows
            if failures:
                return
            try:
                cx, cy = struct.unpack("<hh", bytes(r[0xC186:0xC18A]))
                grid = np.frombuffer(
                    bytes(r[0, 0xA000:0xB000]), dtype=np.uint8
                ).reshape(64, 64)
                expected = np.full((64, 64), 255, dtype=np.uint8)
                l, t = max(0, cx), max(0, cy)
                right, bottom = min(w, cx + 64), min(h, cy + 64)
                expected[t - cy : bottom - cy, l - cx : right - cx] = m.grid[
                    t:bottom, l:right
                ]
                expected[[0, 63], :] = 254
                expected[:, [0, 63]] = 254
                mismatch = np.argwhere(grid != expected)
                assert not len(mismatch), (
                    n,
                    cx,
                    cy,
                    len(mismatch),
                    mismatch[:5].tolist(),
                )
                if old is not None:
                    changes[((cx - old[0]) // 8, (cy - old[1]) // 8)] += 1
                old = (cx, cy)
                seen = [
                    0xA000 + dy * 64 + dx
                    for py, px, _ in cells[starts[n - 1] : starts[n]]
                    if 1 <= (dy := py - cy) <= 62
                    and 1 <= (dx := px - cx) <= 62
                    and expected[dy, dx] == 255
                ]
                actual = [
                    r[6, 0xDA00 + i] + 256 * r[6, 0xDB00 + i]
                    for i in range(r[6, 0xDFFC])
                ]
                assert seen == actual, (n, cx, cy, seen[:5], actual[:5])
                sizes[check_indexes(g, cx, cy, expected)] += 1
                samples += 1
                windows += len(actual)
            except Exception as exc:
                failures.append(repr(exc))

        try:
            g.hook_register(end >> 16, end & 65535, inspect, None)
            for buttons in ("up+a", "up+right", "down+left", "up", "down"):
                old = None
                c.view(x, y, yaw, 5)
                for button in buttons.split("+"):
                    g.button_press(button)
                g.tick(340, False)
                for button in buttons.split("+"):
                    g.button_release(button)
                assert not failures and old is not None, (n, buttons, failures)
            print(n, samples, windows, flush=True)
        finally:
            c.gb.stop(save=False)
    print(
        "compact",
        sum(c for n, c in sizes.items() if n <= 96),
        "dense",
        sum(c for n, c in sizes.items() if n > 96),
        "total objects",
        sum(n * c for n, c in sizes.items()),
    )
    assert all(
        any(s * d[axis] > 0 for d in changes) for s in (-1, 1) for axis in (0, 1)
    ), changes
    print(
        "Grids",
        samples,
        "cells",
        samples * 4096,
        "portal addresses",
        windows,
        "shifts",
        dict(changes),
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]))
