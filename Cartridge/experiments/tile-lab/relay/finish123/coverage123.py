"""Validate Hangar's CPU route and all 128-direction streams in the linked ROM.

Run with no argument for v122 or supply the path to a candidate .gbc. This
checks every cell and every stored path at its own camera origin. CPU probes
check directory lookups. The standalone audit also records which table
each gameplay route requests. Rendering and FPS have separate checks.
"""

from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

import build118 as dense
import build122
import check118
import check_cells90 as probe
import check_grid90 as grid
import compare_grid90 as routes
from columns102 import save

OUT = build122.OUT.parent / "finish123" / "coverage"


def verify(rom):
    if not __debug__:
        raise RuntimeError("Enable assertions for coverage checks")
    mission = dense.fan.level()
    cameras = dense.trace()
    _, cells, _ = dense.layout(cameras)
    expected = np.zeros((*mission.grid.shape, 4), dtype="u1")
    for (r, c), record in cells.items():
        expected[r, c] = tuple(record)
        assert grid.decode(rom, 16 * c + 8, 16 * r + 8) == tuple(record)
    paths = events = longest = 0
    for x, y, _, traces in cameras:
        bank, slot, *_ = grid.decode(rom, x, y)
        stream = check118.words(rom, bank, slot)
        for addr, actual in zip(stream, traces, strict=True):
            assert check118.path_at(rom, addr) == actual
            paths += 1
            events += len(actual) // 2
            longest = max(longest, len(actual) // 2)
    assert paths == len(cameras) * 128 == 825344
    # The isolated route probe uses $7000 for its own recorder. v118 stores
    # angle deltas there. They are read after GridHit, beyond the probe exit.
    # Reclaim the recorder space only in the disposable in-memory image.
    image = bytearray(rom)
    base = probe.BANK * dense.PAGE
    assert image[base + 0x79 : base + 0x7F] == bytes.fromhex("c2 00 41 cd ee 15")
    image[base + 0x3000 : base + 0x3080] = b"\xff" * 128
    _, labels = probe.link.assembly()
    totals, hits = probe.exercise(image, labels, probe.cases(mission, expected))
    assert hits["map"] == 17312 * 5 and hits["optical"] == 83 * 5
    assert sum(hits.values()) == 86975 and sum(totals.values()) == 124050
    return dict(
        cameras=len(cameras),
        bearings=128,
        paths=paths,
        events=events,
        longest=longest,
        mapped=hits["map"] // 5,
        openings=hits["optical"] // 5,
        cpu_hits=sum(hits.values()),
        rejected_solid=totals["solid"],
        rejected_guard=totals["guard"],
        rejected_bounds=totals["bounds"],
        probes=sum(totals.values()),
    )


def origins(rom):
    """Count consecutive uses of the same bearing table, not rendered frame hits."""
    key = sha256(rom).hexdigest()
    for name, (pose, keys, duration) in routes.ROUTES.items():
        camera = routes.camera(rom)
        try:
            gb = camera.view(*pose, routes.VIEW_SHARED)
            tables, events = [], []

            def collect(event):
                if event == "grid":
                    regs = gb.register_file
                    tables.append((regs.B, regs.C))
                events.append(event)

            routes.watch(gb, "grid", collect)
            result = routes.measure(gb, keys, duration)
            assert not result["overflow"] and result["end_mode"] == 1
            counts = routes.counts(events)
            assert counts["grid"] == len(tables) and not counts["live"]
            yield dict(
                sha256=key,
                route=name,
                **counts,
                unique_tables=len(set(tables)),
                repeated_tables=sum(a == b for a, b in zip(tables, tables[1:])),
            )
        finally:
            camera.gb.stop(save=False)


def audit(path):
    rom = path.read_bytes()
    result = dict(sha256=sha256(rom).hexdigest(), **verify(rom))
    assert path.read_bytes() == rom
    OUT.mkdir(parents=True, exist_ok=True)
    save(OUT / f"{path.stem}.csv", [result])
    print(path.name, result, flush=True)
    save(OUT / f"{path.stem}-origins.csv", list(origins(rom)))


if __name__ == "__main__":
    for image in list(map(Path, sys.argv[1:])) or [build122.TARGET]:
        audit(image)
