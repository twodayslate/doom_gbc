"""Development check for Glide parallax radius and the radial view limit."""

from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import numpy as np
import compare_grid90 as metrics
from build_grid90 import build, save
import fans90 as fan
from measure90 import camera, measure, VIEW_SHARED
from benchmark_fps import REFRESH_HZ


def trial():
    cases = [s for s in metrics.shots()[0] if s.background]
    rotated = list(metrics.shift(cases))
    pc4 = {
        s.name: metrics.pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0]
        for s in cases
    }
    desktop, _ = metrics.matched.capture(metrics.BASE, rotated, desktop=True)
    rows = []
    with TemporaryDirectory(dir=fan.ROOT) as tmp:
        path = Path(tmp) / "test.gbc"
        for distance in (944, 640, 480):
            with patch.object(fan, "RANGE", distance):
                data = fan.pack(fan.level(), 3)
            for radius in (272, 160, 480):
                raw, stats = build(data, radius=radius)
                path.write_bytes(raw)
                row = dict(
                    limit=distance,
                    radius=radius,
                    cameras=sum(s["cameras"] for s in stats),
                    banks=len(stats),
                )
                with patch.dict(metrics.ROMS, {"grid": path}):
                    for name, test, group, ref in [
                        ("pc4", "forced", cases, pc4),
                        ("rotated", "rotated", rotated, desktop),
                    ]:
                        actual, p, paths = metrics.capture("grid", group, test)
                        assert all(v["grid"] and not v["live"] for v in paths.values())
                        s = metrics.matched.scores(group, ref, actual, "grid")
                        row[name] = s["agreement"]
                        row[name + "_exact"] = s["exact"]
                    with patch.object(metrics.bench_relay, "ROMS", metrics.ROMS):
                        control = [r for r, _ in metrics.bench_relay.controls("grid")]
                    row["continuous"] = round(
                        sum(r["flips"] for r in control) * REFRESH_HZ / 810, 3
                    )
                    for name in (
                        "curved",
                        "combat-offset",
                        "climb-offset",
                        "walkway-offset",
                    ):
                        pose, keys, n = metrics.ROUTES[name]
                        c = camera(raw)
                        try:
                            row[name] = measure(c.view(*pose, VIEW_SHARED), keys, n)[
                                "world_fps"
                            ]
                        finally:
                            c.gb.stop(save=False)
                rows.append(row)
                print(row, flush=True)
                save("sweep", rows)


if __name__ == "__main__":
    trial()
