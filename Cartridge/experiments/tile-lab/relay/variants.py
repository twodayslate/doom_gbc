"""Compare the cost of edge profiles and the larger paired lookup on final settings."""

from hashlib import sha256

import numpy as np

from bench_relay import (
    BASE,
    OUT,
    ROMS,
    REFRESH_HZ,
    capture,
    controls,
    save,
    shots,
    trace,
)
from compile_relay import build
from matched import scores
from score import pair


def run():
    cases = [s for s in shots()[0] if s.background]
    ref, poses = capture(BASE, cases, desktop=True)
    pc = {s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases}
    rows = []
    (OUT / "wallsonly.gbc").write_bytes(build(edges=False))
    for name in ["wallsonly", "r20", "r40small", "r40"]:
        path = OUT / (name + ".gbc")
        ROMS[name] = path
        data = path.read_bytes()
        actual, others = capture(path, cases)
        assert others == poses
        seq = [r for r, _ in controls(name)]
        total = sum(r["refreshes"] for r in seq)
        flips = sum(r["flips"] for r in seq)
        row = dict(
            build=name,
            desktop=scores(cases, ref, actual, name)["agreement"],
            pc4=scores(cases, pc, actual, name)["agreement"],
            controls_fps=round(flips * REFRESH_HZ / total, 3),
            turn_fps=trace(data, "turn", False)[0]["world_fps"],
            combat_fps=trace(data, "combat", False)[0]["world_fps"],
            sha256=sha256(data).hexdigest(),
        )
        print(row, flush=True)
        rows.append(row)
    save("variants", rows)


if __name__ == "__main__":
    run()
