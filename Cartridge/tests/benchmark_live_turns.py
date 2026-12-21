"""Measure visible Hangar turns with the original actors, weapon and sound enabled."""
import argparse
import csv
import sys
from pathlib import Path

from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad, encounter


# Original Doom coordinates. The two exit poses separate the grilles from the corridor.
SCENES = (
    ("Entrance", 1056, -3616, 64),
    ("Computer room", 2131, -2518, 220),
    ("Exit grilles", 3008, -4208, 64),
    ("Exit passage", 3010, -3680, 65),
)
MODES = ((1, "Dithered + color"), (3, "Dithered"), (0, "Textured"))


def measure(gb, button, refreshes):
    previous = gb.screen.ndarray[:112].tobytes()
    page = gb.memory[0xff40] & 8
    last = changes = publications = 0
    longest_gap = 0
    gb.button_press(button)
    try:
        for frame in range(1, refreshes + 1):
            gb.tick(1, True)
            if gb.memory[0xc1a4] != 1:
                raise RuntimeError("Left gameplay during a turn")
            current = gb.screen.ndarray[:112].tobytes()
            if current != previous:
                changes += 1
                longest_gap = max(longest_gap, frame - last)
                last = frame
                previous = current
            current_page = gb.memory[0xff40] & 8
            if current_page != page:
                publications += 1
                page = current_page
    finally:
        gb.button_release(button)
    longest_gap = max(longest_gap, refreshes - last)
    return publications, changes, round(changes * REFRESH_HZ / refreshes, 2), longest_gap


def run(rom, wad, refreshes, episode=False):
    data = rom.read_bytes()
    if episode:
        cameras = []
        for number in range(1, 10):
            mission = Mission(data, wad, number)
            _, _, x, y, yaw = encounter(mission)
            cameras.append((mission, number, f"E1M{number}", x, y, yaw))
    else:
        mission = Mission(data, wad, 1)
        cameras = [(mission, 1, scene, x - mission.ox, mission.oy - y, yaw)
                   for scene, x, y, yaw in SCENES]
    for mission, number, scene, x, y, yaw in cameras:
        for mode, label in MODES:
            for direction in ("left", "right"):
                # Start a fresh machine for each recording. Input queues and
                # pending DMA are part of the timing being measured.
                camera = Camera(data, mission, number)
                try:
                    gb = camera.view(x, y, yaw, mode)
                    result = measure(gb, direction, refreshes)
                finally:
                    camera.gb.stop(save=False)
                yield scene, label, direction, refreshes, *result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--refreshes", type=int, default=180)
    parser.add_argument("--episode", action="store_true", help="Use one paired-enemy encounter per mission")
    parser.add_argument("--min-fps", type=float, help="Require every measured turn in the candidate ROM to reach this rate")
    args = parser.parse_args()
    if args.refreshes < 1:
        parser.error("--refreshes must be positive")
    writer = csv.writer(sys.stdout)
    writer.writerow(("build", "scene", "view", "input", "refreshes", "world_page_flips",
                     "distinct_play_area_frames", "gameplay_fps", "longest_hold_refreshes"))
    wad = Wad(args.wad)
    misses = []
    for label, path in (("before", args.baseline), ("after", args.rom)):
        if path:
            for row in run(path, wad, args.refreshes, args.episode):
                writer.writerow((label, *row))
                if label == "after" and args.min_fps is not None and row[-2] < args.min_fps:
                    misses.append(f"{row[0]} / {row[1]} / {row[2]} ({row[-2]:.2f})")
    if misses:
        raise SystemExit(f"{len(misses)} turns below {args.min_fps:g} FPS: " + ", ".join(misses))
