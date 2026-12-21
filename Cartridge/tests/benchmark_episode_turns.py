"""Measure displayed motion and page-flip stalls in matched Episode One encounters."""
import argparse
import csv
import io
import math
import sys
from multiprocessing import Pool
from pathlib import Path

from benchmark_turn import REFRESH_HZ, sweep
from test_episode_consistency import Camera, Mission, Wad, encounter


def run_mission(args):
    number, path, wad = args
    rom = path.read_bytes()
    mission = Mission(rom, Wad(wad), number)
    _, _, x, y, yaw = encounter(mission)
    camera = Camera(rom, mission, number)
    rows = []
    try:
        for mode, label in ((1, "Dithered + color"), (3, "Dithered"), (0, "Textured")):
            gb = camera.view(x, y, yaw, mode)
            state = io.BytesIO()
            gb.save_state(state)
            for button in ("left", "right"):
                state.seek(0)
                gb.load_state(state)
                gaps = []
                frames, flips, changed, quarter = sweep(gb, button, gaps)
                gaps.sort()
                rows.append((f"E1M{number}", x, y, yaw, label, button, frames, flips, changed,
                             round(changed * REFRESH_HZ / frames, 2),
                             round(1000 * gaps[math.ceil(.95 * len(gaps)) - 1] / REFRESH_HZ),
                             round(1000 * max(gaps) / REFRESH_HZ), round(quarter, 2)))
    finally:
        camera.gb.stop(save=False)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout)
    writer.writerow(("mission", "x", "y", "yaw", "mode", "turn", "refreshes", "page_flips",
                     "distinct_frames", "distinct_fps", "p95_flip_ms", "max_flip_ms", "quarter_turn_s"))
    with Pool(args.jobs) as pool:
        for rows in pool.imap(run_mission, ((n, args.rom, args.wad) for n in range(1, 10))):
            writer.writerows(rows)
            sys.stdout.flush()
