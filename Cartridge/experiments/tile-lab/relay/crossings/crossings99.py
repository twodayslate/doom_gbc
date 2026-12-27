"""Reconstruct the floor-clip lists from raw ray events on moving cameras."""

from collections import Counter
import csv
from hashlib import sha256
from bench99 import BEFORE, OUT, PIN
from compare_single import ROUTES
from compile_relay import PAGE
from frame98 import CASES
from measure90 import VIEW_SHARED, camera, measure


def capture(rom, route, tables):
    c = camera(rom)
    pose, buttons, n = ROUTES[route]
    counts = Counter()
    errors = []
    edges = None
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory

        def visit(tag):
            nonlocal edges
            if tag == "begin":
                assert edges is None
                edges = []
                return
            if edges is None:
                return  # Ignore an incomplete first column at the route boundary.
            col = m[0xFFA8]
            assert 0 <= col < 20
            if tag == "end":
                assert m[7, 0xD3C0 + col] == len(edges), (
                    col,
                    edges,
                    m[7, 0xD3C0 + col],
                )
                for i, (z, y, h) in enumerate(edges):
                    slot = 8 * col + i
                    pair = 0xD280 + 2 * slot
                    assert (
                        m[7, pair : pair + 2] == [z, y] and m[7, 0xD540 + slot] == h
                    ), (col, i, z, y, h)
                counts["columns"] += 1
                counts["clips"] += len(edges)
                counts["max_clips"] = max(counts["max_clips"], len(edges))
                edges = None
                return
            # At $419F the corrected depth and new sector are still unset.
            addr = 0xD700 + m[0xFFA5]
            far = m[addr + 3]
            if far >= 253:
                counts["terminal"] += 1
                return
            near = m[0xFFA4]
            a, b = m[0xD800 + near], m[0xD800 + far]
            upper = m[0xD900 + near] != m[0xD900 + far]
            if a == b:
                counts["ceiling_only" if upper else "unchanged"] += 1
                return
            counts["both" if upper else "floor_only"] += 1
            counts["rises" if b > a else "drops"] += 1
            high = max(a, b)
            level = max(0, min(39, high - m[0xFFA2]))
            z = tables[m[0xFFAB] * 256 + m[addr]]
            row = tables[0x6A00 + (level // 2) * 256 + 2 * z + (level & 1)]
            if row < 28 and len(edges) < 8:
                edges.append((tables[0x5880 + z], row * 4, high))

        def checked(tag):
            if not errors:
                try:
                    visit(tag)
                except Exception as e:
                    errors.append((tag, gb.frame_count, e))

        for pc, tag in ((0x418D, "begin"), (0x419F, "record"), (0x446E, "end")):
            gb.hook_register(115, pc, checked, tag)
        result = measure(gb, buttons, n)
        if errors:
            raise AssertionError((route, errors[0])) from errors[0][-1]
        assert not result["overflow"] and result["end_mode"] == 1
        assert counts["columns"] > 500
        return dict(
            route=route,
            fps=result["world_fps"],
            **{
                k: counts[k]
                for k in (
                    "columns",
                    "terminal",
                    "floor_only",
                    "ceiling_only",
                    "both",
                    "unchanged",
                    "rises",
                    "drops",
                    "clips",
                    "max_clips",
                )
            },
        )
    finally:
        c.gb.stop(save=False)


def run():
    old = BEFORE.read_bytes()
    assert sha256(old).hexdigest() == PIN
    tables = old[114 * PAGE : 116 * PAGE]
    rows = []
    for build, rom in (("before", old), ("after", (OUT / "both.gbc").read_bytes())):
        for route in CASES[6:]:
            row = dict(
                build=build,
                **capture(rom, route, tables),
                sha256=sha256(rom).hexdigest(),
            )
            rows.append(row)
            print(row, flush=True)
    with (OUT / "crossings.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    run()
