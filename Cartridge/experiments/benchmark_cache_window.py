"""Time native cache refills and verify their 4,096 cells against the cartridge maps."""
import argparse
import csv
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_episode_consistency import Camera, Mission, Wad, encounter


def checked_refills(rom, wad):
    data = rom.read_bytes()
    symbols = {parts[1]: int(parts[2], 16) for line in
               Path(str(rom)+".debug/symbols.noi").read_text().splitlines()
               if (parts := line.split()) and parts[0] == "DEF"}
    for number in range(1, 10):
        mission = Mission(data, wad, number)
        cam = Camera(data, mission, number)
        gb = cam.gb
        started = None
        samples = {}

        def begin(_):
            nonlocal started
            started = gb._cycles()

        def sealed(_):
            x, y = struct.unpack("<hh", bytes(gb.memory[0xc186:0xc18a]))
            grid = mission.grid
            expected = np.full((64, 64), 255, np.uint8)
            x0, x1 = max(0, -x), min(64, grid.shape[1]-x)
            y0, y1 = max(0, -y), min(64, grid.shape[0]-y)
            if x0 < x1 and y0 < y1:
                expected[y0:y1, x0:x1] = grid[y+y0:y+y1, x+x0:x+x1]
            expected[[0, -1], :] = expected[:, [0, -1]] = 254
            current = np.array(gb.memory[0, 0xa000:0xb000], np.uint8).reshape(64, 64)
            assert np.array_equal(current, expected), (number, x, y)
            samples[x, y] = gb._cycles()-started

        try:
            for name, fn in (("_fill_cache", begin), ("_cache_sight_portals", sealed)):
                addr = symbols[name]
                gb.hook_register(addr >> 16, addr & 65535, fn, None)
            _, _, x, y, _ = encounter(mission)
            for yaw in (0, 64, 128, 192):
                cam.view(x, y, yaw, 1)
            assert len(samples) == 4
            for (cx, cy), cycles in samples.items():
                yield number, cx, cy, cycles
        finally:
            gb.stop(save=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "rom", "wad", "output"):
        p.add_argument("--"+name, required=True, type=Path)
    args = p.parse_args()
    wad = Wad(args.wad)
    with args.output.open("w", newline="") as out:
        rows = csv.writer(out)
        rows.writerow(("build", "mission", "grid_x", "grid_y", "cycles_through_seal"))
        for name, path in (("release", args.baseline), ("experiment", args.rom)):
            for row in checked_refills(path, wad):
                rows.writerow((name, *row))
