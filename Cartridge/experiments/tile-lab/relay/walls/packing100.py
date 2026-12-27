"""Choose global slot offsets with the v99 request stream, then test on other poses.

A replay estimates collisions only. Use the instrumented cartridge for
actual hit counts since the timing and cache invalidations can change.
"""

import csv
from hashlib import sha256
from random import Random

from bench100 import BEFORE, OUT, PIN
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, measure

INK = (4, 5, 20, 21, 52, 53, 69, 84)
BASE = tuple((ink * 3) & 63 for ink in INK)
SWAP = tuple((27 * (ink // 16 + 16 * ink)) & 63 for ink in INK)


def requests(rom, route, delta):
    (x, y, yaw), buttons, n = ROUTES[route]
    c = camera(rom)
    try:
        gb = c.view(x, y, (yaw + delta) % 256, VIEW_SHARED)
        m = gb.memory
        rows = []

        def stamp(tag):
            ink = INK.index(gb.register_file.C)
            z = m[0xFFA3]
            key = ink << 24 | z << 16 | m[0xFFA4] << 8 | m[0xFFA2]
            rows.append((m[0xA340], key, z, ink))

        gb.hook_register(115, 0x4385, stamp, None)
        result = measure(gb, buttons, n)
        assert result["end_mode"] == 1 and not result["overflow"]
        return rows
    finally:
        c.gb.stop(save=False)


def hits(trace, offsets):
    tags = [-1] * 64
    keys = [-1] * 64
    count = 0
    for epoch, key, z, ink in trace:
        slot = (z + offsets[ink]) & 63
        if key == keys[slot]:
            count += 1
        elif tags[slot] == epoch:
            continue
        tags[slot] = epoch
        keys[slot] = key
    return count


def optimize(traces):
    rng = Random(17)
    order = list(range(len(INK)))
    offsets = list(SWAP)
    for _ in range(3):
        rng.shuffle(order)
        for ink in order:
            if not ink:
                continue
            scores = []
            for choice in range(64):
                offsets[ink] = choice
                scores.append(sum(hits(t, offsets) for t in traces))
            offsets[ink] = max(range(64), key=lambda i: (scores[i], i))
    return tuple(offsets)


def run():
    rom = BEFORE.read_bytes()
    assert __debug__ and sha256(rom).hexdigest() == PIN
    traces = {
        (d, r): requests(rom, r, d)
        for d in (0, -8, 8, -4, -2, -1, 1, 2, 4)
        for r in (CASES[6:] if abs(d) in (0, 8) else CASES[9:])
    }
    placements = {
        "base": BASE,
        "swapped": SWAP,
        "standard": optimize([v for (d, r), v in traces.items() if d == 0]),
        "wide": optimize([v for (d, r), v in traces.items() if abs(d) in (0, 8)]),
    }
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "packing.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "placement",
                "offsets",
                "training",
                "route",
                "delta",
                "requests",
                "predicted_hits",
            ]
        )
        for name, offsets in placements.items():
            print(name, offsets, flush=True)
            for (d, r), t in traces.items():
                w.writerow(
                    [
                        name,
                        ",".join(map(str, offsets)),
                        int(d == 0 or abs(d) == 8),
                        r,
                        d,
                        len(t),
                        hits(t, offsets),
                    ]
                )


if __name__ == "__main__":
    run()
