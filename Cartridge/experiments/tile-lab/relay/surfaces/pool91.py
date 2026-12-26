"""Measure upload budgets against the same permanent tile library."""

from statistics import mean
from unittest.mock import patch

import numpy as np

import bench91 as b
import compare_grid90 as grid
import floors91
import fifo91
import build91
import walls91
import verify_stream91
from score import pair, difference

ROUTES = (
    "offset",
    "curved",
    "reverse",
    "combat-offset",
    "walkway-offset",
    "climb-offset",
)


def run():
    baseline = b.ROMS["before"]
    files = {
        "both": b.ROMS["both"],
        **{f"stream{k}": b.OUT / f"stream{k}.gbc" for k in (2, 4, 8)},
    }
    save = grid.save

    def record(kind, rows):
        save("pool-" + kind, rows)

    with patch.object(b, "ROMS", files), b.experiment():
        manifest = grid.signature()
        save("pool-builds", manifest)
        with patch.object(grid, "save", record):
            grid.time()
        # Negative control. Remove only the FIFO guard and require the old
        # corruption on the pinned emulator before checking protected builds.
        original = baseline.read_bytes()
        t = walls91.compile_tiles(original)
        raw = floors91.apply(original)
        old = build91.link(raw, t, 2, original_trial=True)
        fixed = fifo91.protect(old)
        check = [
            dict(build="unguarded2", **verify_stream91.check(old, reproduce=True)),
            dict(build="guarded2", **verify_stream91.check(fixed)),
        ]
        timing = b.read("pool-timing")
        cases = [s for s in grid.shots()[0] if s.background]
        reference = np.stack(
            [pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases]
        )
        result = []
        for tag, path in files.items():
            check.append(dict(build=tag, **verify_stream91.check(path.read_bytes())))
            images, _, counts = grid.capture(tag, cases, "forced")
            assert all(r["grid"] == 2 and not r["live"] for r in counts.values())
            rendered = np.stack([images[s.name] for s in cases])
            if tag == "both":
                base = rendered
            changed = (rendered != base).any(-1)
            delta = difference(reference, rendered)
            rates = {r["route"]: float(r["fps"]) for r in timing if r["build"] == tag}
            result.append(
                dict(
                    build=tag,
                    pc4=round(float((delta <= 2).mean()) * 100, 5),
                    exact=round(float((delta == 0).mean()) * 100, 5),
                    changed_pixels=int(changed.sum()),
                    changed_pct=round(float(changed.mean()) * 100, 5),
                    six_route_fps=round(mean(rates[n] for n in ROUTES), 5),
                    combat=rates["combat-offset"],
                    stairs=rates["climb-offset"],
                    walkway=rates["walkway-offset"],
                )
            )
            print(result[-1], flush=True)
        assert manifest == grid.signature()
        save("pool", result)
        save("pool-check", check)
        save(
            "seams",
            list(floors91.audit(baseline.read_bytes(), files["both"].read_bytes())),
        )


if __name__ == "__main__":
    run()
