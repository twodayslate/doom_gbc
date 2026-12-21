"""Measure visible gameplay during the first rotation and the rest of a held turn."""
import argparse
import csv
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad


def revolutions(rom, wad, mission, direction, refreshes):
    data = rom.read_bytes()
    level = Mission(data, wad, mission)
    bank, offset = level.spawn
    pose = struct.unpack_from("<HHB", data, bank * 16384 + offset)
    camera = Camera(data, level, mission, sound=True)
    try:
        gb = camera.view(*pose, 1)
        gb.tick(90, True, True)
        previous = gb.screen.ndarray[:112].tobytes()
        yaw = gb.memory[0xc197]
        distance = start = changes = 0
        first = True
        gb.button_press(direction)
        for tick in range(1, refreshes + 1):
            gb.tick(1, True, True)
            if gb.memory[0xc1a4] != 1:
                raise RuntimeError("Left gameplay during turn")
            current = gb.screen.ndarray[:112].tobytes()
            changes += current != previous
            previous = current
            new_yaw = gb.memory[0xc197]
            distance += abs((new_yaw - yaw + 128) % 256 - 128)
            yaw = new_yaw
            if (first and distance >= 256) or tick == refreshes:
                duration = tick - start
                segment = "first turn" if first else "subsequent turns"
                if first and distance < 256:
                    segment = "partial first turn"
                yield segment, duration, changes, round(REFRESH_HZ * changes / duration, 2)
                start, changes, first = tick, 0, False
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True, nargs="+")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refreshes", type=int, default=1800)
    args = parser.parse_args()
    wad = Wad(args.wad)
    with args.output.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("build", "mission", "direction", "segment", "refreshes", "distinct_frames", "visible_fps"))
        for path in args.rom:
            for number in (1, 5):
                for direction in ("left", "right"):
                    for row in revolutions(path, wad, number, direction, args.refreshes):
                        writer.writerow((path.stem, number, direction, *row))
