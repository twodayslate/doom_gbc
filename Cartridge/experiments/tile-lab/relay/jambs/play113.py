"""Repeat selected schedules from boot, with held controls across cache layers."""

from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from csv import DictReader
from unittest.mock import patch
from hashlib import sha256

import bench_relay
from trials113 import source, build113, save, OUT


class Image(BytesIO):
    def read_bytes(self):
        return self.getvalue()


def play(spec):
    flags, poll, grid, lookup = spec
    data = build113.pace(source(flags), 102, 76, poll, 104, grid, lookup)
    with patch.dict(bench_relay.ROMS, trial=Image(data)):
        steps = [row for row, _ in bench_relay.controls("trial")]
    frames = sum(r["flips"] for r in steps)
    ticks = sum(r["refreshes"] for r in steps)
    return dict(
        flags=flags,
        poll=poll,
        grid=grid,
        lookup=lookup,
        frames=frames,
        refreshes=ticks,
        fps=round(frames * bench_relay.REFRESH_HZ / ticks, 3),
        **{f"part_{i}": r["flips"] for i, r in enumerate(steps, 1)},
        sha256=sha256(data).hexdigest(),
    )


def shortlist():
    specs = [("", 114, 127, 103)]
    # A second pass from boot for every boundary check and the faster
    # measured settings with at most one blank missed per queued frame.
    for name in (
        "variants",
        "scan",
        "refine",
        "display",
        "admission",
        "confirm",
        "window-trials",
    ):
        with (OUT / f"{name}.csv").open() as handle:
            for v in DictReader(handle):
                if name != "variants" and (
                    float(v["grid_mean"]) < 24.720
                    or int(v["worst"]) > 1
                    or float(v["primary"]) < 32.319
                ):
                    continue
                key = (v["flags"], int(v["poll"]), int(v["grid"]), int(v["lookup"]))
                if key not in specs:
                    specs.append(key)
    return specs


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "boot-trials.csv", list(pool.map(play, shortlist())))
