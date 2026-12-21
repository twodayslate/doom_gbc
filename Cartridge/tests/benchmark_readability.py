"""Measure which original Hangar landmarks survive square source-pixel averaging."""

import argparse
import csv
import math
from pathlib import Path

import numpy as np
from PIL import Image

from benchmark_fidelity import SOURCE_GRIDS


def landmarks(x, y):
    """Evaluate fixed regions of the route in original E1M1 map coordinates."""
    if 2900 < x < 3200 and -3560 < y < -3000:
        yield "walkway", 2
    if 2970 < x < 3030 and -4392 <= y <= -4040:
        yield "far_door", 3
    if 1472 <= x < 1536 and -2570 <= y <= -2430:
        yield "near_door", 3
    if y < -4648:
        distance = math.hypot(x - 2912, max(-4800 - y, 0, y + 4736))
        yield ("near_switch" if distance <= 64 else "approach_switch"), 4


def measure(poses, ids):
    last_pose = None
    for i, (pose, image) in enumerate(zip(poses, ids)):
        pose = tuple(pose)
        if pose == last_pose:
            continue
        last_pose = pose
        for landmark, tag in landmarks(*pose[:2]):
            mask = image == tag
            if mask.sum() < 16:
                continue
            original = Image.fromarray(mask.astype(np.uint8) * 255)
            for block in SOURCE_GRIDS.values():
                cells = np.asarray(original.reduce(block)) >= 128
                patch = cells[1:, 1:] & cells[1:, :-1] & cells[:-1, 1:] & cells[:-1, :-1]
                row = dict(refresh=i+1, block=block, landmark=landmark, has_2x2_patch=int(patch.any()))
                if landmark == "walkway":
                    shape = cells.repeat(block, axis=0).repeat(block, axis=1)[:168, :320]
                    row.update(intersection=np.count_nonzero(shape & mask), union=np.count_nonzero(shape | mask))
                yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--track", type=Path, required=True, help="One PC x, y and yaw per line; additional columns are ignored")
    parser.add_argument("--ids", type=Path, required=True, help="Packed 320 × 168 one-byte PC surface IDs per refresh")
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    poses = np.loadtxt(args.track, usecols=(0, 1, 2), dtype=int, ndmin=2)
    ids = np.memmap(args.ids, dtype=np.uint8, mode="r").reshape(-1, 168, 320)
    if len(poses) != len(ids):
        parser.error("The camera and surface captures must have the same number of refreshes")
    with args.csv.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=("refresh", "block", "landmark", "has_2x2_patch", "intersection", "union"))
        writer.writeheader()
        writer.writerows(measure(poses, ids))


if __name__ == "__main__":
    main()
