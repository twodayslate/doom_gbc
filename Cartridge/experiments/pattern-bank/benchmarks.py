"""Time uninstrumented emulator runs, then repeat with instrumentation."""

import csv
import sys

from unittest.mock import patch
from routes import EXTRA, evaluate, headroom, measure, rom
from motion import track
from project import OUT
from pack import NAMES
from scene import hook

ALL = ["densePaint", *NAMES]
MORE = {
    "corridor": (2125, 1178, 190, "up", 104),
    "bend": (2092, 536, 226, "right", 180),
}
EXTRA.update(MORE)


def profile(name, key):
    with patch.dict(measure.trials, EXTRA):
        gb, inputs = headroom.init("fast", key, rom(name))
    counts = dict(requests=0, uploads=0, columns=0)
    active = False
    old = None

    def enter(r):
        nonlocal active, old
        old = bytes(r[1, 0x9770:0x9780])
        active = True

    def live(r):
        nonlocal active
        active = False

    def done(r):
        nonlocal active
        if not active:
            return
        requested = sum(v > 0 for v in r[0xD6E0:0xD6E8][::2])
        new = bytes(r[1, 0x9770:0x9780])
        changed = sum(old[i : i + 2] != new[i : i + 2] for i in range(0, 16, 2))
        assert changed <= requested
        counts["uploads"] += requested if name == "Library" else changed
        counts["requests"] += requested
        counts["columns"] += sum(
            119 < n <= 127 and a & 8 != 0
            for y in range(14)
            for n, a in zip(
                r[0xD000 + 32 * y : 0xD014 + 32 * y],
                r[0xD200 + 32 * y : 0xD214 + 32 * y],
            )
        )
        active = False

    try:
        hook(gb, 0xEB7A9C, enter)
        hook(gb, "_render_source_bsp", live)
        hook(gb, "_project_masked_faces", done)
        for _ in measure.steps(gb, inputs):
            pass
    finally:
        gb.stop(save=False)
    assert counts["uploads"] <= counts["requests"]
    if name == "Library":
        assert counts["uploads"] == counts["requests"], (key, counts)
    return dict(name=name, test=key, **counts)


def write_rows(path, rows):
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def combine():
    def rows(name):
        with (OUT / (name + ".csv")).open() as f:
            return list(csv.DictReader(f))

    write_rows(OUT / "patterns-times.csv", [r for name in ALL for r in rows(name)])
    write_rows(
        OUT / "patterns-motion.csv",
        [track(name, test) for name in ALL for test in ("attack", "replay")],
    )
    write_rows(
        OUT / "patterns-dma.csv",
        [
            profile(name, test)
            for name in NAMES[:-1]
            for test in ("turn", "attack", "replay", "crossing", "corridor")
        ],
    )


if __name__ == "__main__":
    for name in sys.argv[1:] or ALL:
        if name == "combine":
            combine()
        else:
            evaluate(name)
