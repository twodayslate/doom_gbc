"""Repeat selected schedules from boot, with held controls across cache layers."""

from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from unittest.mock import patch
from hashlib import sha256

import bench_relay
from trials112 import source, build112, save, OUT


class Image(BytesIO):
    def read_bytes(self):
        return self.getvalue()


def play(spec):
    flags, poll, grid, lookup = spec
    data = build112.pace(source(flags), 102, 76, poll, 104, grid, lookup)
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


if __name__ == "__main__":
    tests = [(f, 114, 122, 98) for f in ("", "d", "rdwt", "sd")]
    tests += [(f, 114, 127, 103) for f in ("", "rdwt")]
    tests += [
        ("d", poll, grid, lookup)
        for poll in (107, 111, 113, 114, 115)
        for grid in (122, 124, 128)
        for lookup in (100, 102, 104)
    ]
    tests += [
        ("d", poll, grid, lookup)
        for poll in (105, 107, 108, 109, 110, 112, 114)
        for grid, lookup in (
            (122, 102),
            (124, 102),
            (125, 100),
            (127, 101),
            (129, 102),
            (127, 103),
        )
        if ("d", poll, grid, lookup) not in tests
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "boot-trials.csv", list(pool.map(play, tests)))
