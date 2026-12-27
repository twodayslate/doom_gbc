"""Separate art from runtime cost and score each static art change on hardware pixels."""

from hashlib import sha256
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
from build116 import OUT, BEFORE, link
from columns102 import save
import compare_grid90 as grid
import matched
from score import pair
import finish116
from frame98 import CASES, collect


def run():
    baseline = BEFORE.read_bytes()
    cpu = link(baseline, "speed")
    final = link(baseline)
    assert (OUT / "both.gbc").read_bytes() == final and (
        OUT / "speed.gbc"
    ).read_bytes() == cpu
    frames = []
    for route in CASES:
        old, new = (collect(r, route, False)[1] for r in (cpu, final))
        assert old == new, route
        frames.append(
            dict(
                route=route,
                cpu_sha256=sha256(cpu).hexdigest(),
                final_sha256=sha256(final).hexdigest(),
                **new,
            )
        )
    save(OUT / "art-timing.csv", frames)
    cases = [s for s in grid.shots()[0] if s.background]
    assert len(cases) == 123
    empty = np.zeros((112, 160, 3), "u1")
    ref = {s.name: pair(s.pc, empty, "pc-4x4")[0] for s in cases}
    rows = []
    for name, r, paths in [
        ("speed", cpu, ["forced", "cached"]),
        ("colors", finish116.patch(cpu, detail=False), ["forced", "cached"]),
        ("patterns", finish116.patch(cpu, palette=False), ["forced"]),
        ("with_ridges", finish116.patch(cpu, sky=True), ["forced"]),
        ("both", final, ["forced", "cached"]),
    ]:
        with TemporaryDirectory(dir=OUT) as d:
            path = Path(d) / "test.gbc"
            path.write_bytes(r)
            with patch.object(grid, "ROMS", {"grid": path}):
                for test in paths:
                    actual, _, calls = grid.capture("grid", cases, test)
                    for group, subset in [
                        ("all", cases),
                        ("landmarks", cases[:7]),
                        ("remaining", cases[7:]),
                    ]:
                        rows.append(
                            dict(
                                test=test,
                                group=group,
                                sha256=sha256(r).hexdigest(),
                                **matched.scores(subset, ref, actual, name),
                            )
                        )
                    assert grid.total(calls.values())["live"] == 0
                    print(rows[-3], flush=True)
    save(OUT / "art-trials.csv", rows)


if __name__ == "__main__":
    run()
