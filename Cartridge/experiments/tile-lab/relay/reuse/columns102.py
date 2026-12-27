"""Measure potential reuse before the packer overwrites each destination page."""

from collections import Counter
import csv
from hashlib import sha256

import numpy as np
from frame98 import HOOKS, CASES, collect, ROUTES, VIEW_SHARED, measure, camera
from bench102 import BEFORE, OUT, PIN


def plane(m):
    return (
        np.frombuffer(bytes(m[0xD000:0xD400]), dtype=np.uint8)
        .reshape(2, 16, 32)[:, :14, :20]
        .copy()
    )


def capture(rom, route):
    pose, keys, n = ROUTES[route]
    c = camera(rom)
    draws = []
    partial = {}
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory

        def record(phase):
            page = m[0xFF70] & 7
            assert page in (2, 3)
            if phase == "pack":
                partial.clear()
                partial.update(page=page, prior=plane(m))
            elif partial and phase == "writer":
                assert page == partial["page"]
                assert max(m[0xDE60:0xDF00]) < 128, "deck index exceeds its ramp"
                partial.update(tags=plane(m)[0], wall=bytes(m[0xD4E0:0xD4F4]))
            elif phase == "-writer" and "tags" in partial:
                assert page == partial["page"]
                draws.append(dict(**partial, final=plane(m)))
                partial.clear()

        for k in ("pack", "writer", "-writer"):
            gb.hook_register(*HOOKS[k], record, k)
        result = measure(gb, keys, n)
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1] and not result["overflow"]
    return draws


def analyze(rom, route):
    draws = capture(rom, route)
    counts = Counter()
    rows = [Counter() for _ in range(14)]
    old = {}
    for item in draws:
        prior, result = item["prior"], item["final"]
        p = item["page"]
        tags = item["tags"]
        wall = item["wall"]
        eq = (prior == result).all(0)
        adj = (result[:, :, 1:] == result[:, :, :-1]).all(0)
        counts.update(
            columns=20,
            cells=280,
            matched_cells=int(eq.sum()),
            matched_columns=int(eq.all(0).sum()),
            neighbor_pairs=19,
            equal_neighbors=int(adj.all(0).sum()),
        )
        if p in old:
            other = old[p]
            same = (result == other["final"]).all(0)
            counts.update(
                revisit=20,
                equal_previous=int(same.all(0).sum()),
                previous_survived=int((prior == other["final"]).all((0, 1)).sum()),
                tag_matches=int((tags == other["tags"]).all(0).sum()),
            )
        old[p] = item
        for j in range(20):
            w = bool(wall[j])
            run = 0
            for y in (0, 1, 3, 2, 6, 7, 5, 4, 12, 13, 9, 8, 10, 11):
                t = tags[y, j]
                if w and 66 <= t < 121 and (y == 0 or run):
                    val = "stream"
                    run += 1
                else:
                    run = 0
                    if t < 66 or (not w and t < 121):
                        val = "static"
                    elif t < 121:
                        val = "wall"
                    elif t == 142:
                        val = "join"
                    elif t < 144:
                        val = "edge"
                    elif (y <= 3 or y >= 10) and not rom[
                        117 * 16384 + 0x4B00 + t.item()
                    ]:
                        val = "deck"
                    else:
                        val = "normal"
                rows[y].update({val: 1, "unchanged": int(eq[y, j]), "total": 1})
    return dict(route=route, draws=len(draws), **counts), rows


def save(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
            lineterminator="\n",
            restval=0,
        )
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    data = BEFORE.read_bytes()
    assert sha256(data).hexdigest() == PIN
    OUT.mkdir(exist_ok=True, parents=True)
    summary, rows = [], []
    for route in CASES[6:]:
        info, table = analyze(data, route)
        summary.append(info)
        print(info, flush=True)
        rows.extend(dict(route=route, row=y, **c) for y, c in enumerate(table))
    save(OUT / "columns.csv", summary)
    save(OUT / "rows.csv", rows)
