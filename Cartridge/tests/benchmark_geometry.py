"""Compare native world updates against the same Hangar poses with actors removed."""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np

from benchmark_fps import REFRESH_HZ
from benchmark_live_turns import measure
from test_episode_consistency import Camera, Mission, Wad, position


# Original IWAD coordinates. Walking trials end before reaching an obstacle.
TRIALS = (
    ("Entrance", 1056, -3616, 64, "right", 360),
    ("Entrance", 1056, -3616, 64, "left", 360),
    ("Armor landing", 84, -3232, 128, "right", 360),
    ("Armor landing", 84, -3232, 128, "left", 360),
    ("Armor landing", 84, -3264, 128, "down", 144),
    ("Entrance hall", 770, -3264, 128, "up", 108),
    ("Exit passage", 3008, -3680, 65, "right", 360),
    ("Exit corridor", 3008, -4208, 64, "up", 96),
    ("Exit corridor at walking speed", 3008, -4208, 64, "up", 72),
    ("Computer room", 2131, -2518, 220, "right", 360),
)


def benchmark(path, wad, variant):
    data = path.read_bytes()
    m = Mission(data, wad, 1)
    camera = Camera(data, m, 1)
    try:
        for room, x, y, yaw, key, count in TRIALS:
            geometry = variant == "geometry"
            gb = camera.view(x-m.ox, m.oy-y, yaw, 1, geometry=geometry,
                             hidden=range(m.objects) if variant == "actors hidden" else ())
            gb.tick(90, True)
            if geometry:
                assert gb.memory[0xc2fe] == 1 and not gb.memory[0xff40] & 2
                assert (gb.memory[0xc102] | gb.memory[0xc103]) == 0, "actor list must be empty"
                assert len(np.unique(gb.screen.ndarray[:112, :, :3].reshape(-1, 3), axis=0)) >= 3
            if room == "Exit corridor at walking speed":
                gb.button_press(key)
                gb.tick(24, True)
            start = position(gb)
            pages, changes, rate, gap = measure(gb, key, count)
            end = position(gb)
            if key in ("up", "down") and geometry:
                assert abs(start[0]-end[0])+abs(start[1]-end[1]) > 100, (room, start, end)
            yield (variant, room, key, count, pages, changes, rate, gap,
                   round(pages*REFRESH_HZ/count, 2))
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--wad", required=True, type=Path)
    parser.add_argument("--baseline-geometry", action="store_true",
                        help="Use the baseline ROM's geometry-only mode for a like-for-like comparison")
    parser.add_argument("--min-turn-fps", type=float,
                        help="Fail if any geometry-only turn falls below this visible rate")
    args = parser.parse_args()
    missed = []
    writer = csv.writer(sys.stdout)
    writer.writerow(("build", "variant", "Hangar location", "input", "LCD refreshes",
                     "world page flips", "distinct visible frames", "visible FPS",
                     "longest hold (refreshes)", "world page FPS"))
    wad = Wad(args.wad)
    previous_view = "geometry" if args.baseline_geometry else "actors hidden"
    for label, path, variant in (("previous", args.baseline, previous_view),
                                 ("updated", args.rom, "geometry"),
                                 ("previous", args.baseline, "gameplay"),
                                 ("updated", args.rom, "gameplay")):
        if path:
            for row in benchmark(path, wad, variant):
                writer.writerow((label, *row))
                sys.stdout.flush()
                if (args.min_turn_fps is not None and label == "updated" and variant == "geometry"
                        and row[2] in ("left","right") and row[6]<args.min_turn_fps):
                    missed.append((row[1],row[2],row[6]))
    if missed:
        raise SystemExit(f"Geometry turn target missed: {missed}")
