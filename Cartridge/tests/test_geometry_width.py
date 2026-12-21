"""Verify that both geometry framebuffers render through the edges of the LCD."""
import argparse
import struct
from pathlib import Path

import numpy as np

from test_episode_consistency import Camera, Mission, Wad


def displayed_post_width(gb):
    page = gb.memory[0xc2db]
    return gb.memory[page, 0xd1bc] if page in (2, 3) else 0


def check_release(camera, pose, mission):
    for geometry in (True, False):
        gb = camera.view(*pose, 1, geometry=geometry)
        gb.button_press("left")
        widths = set()
        for _ in range(120):
            gb.tick(1, True)
            widths.add(displayed_post_width(gb))
        assert widths & {2, 4}, ("grouped wall posts never reached the LCD", mission, geometry)
        gb.button_release("left")
        gb.tick(60, True)
        assert displayed_post_width(gb) == 1, ("coarse view after release", mission, geometry)


def check(rom, wad, check_posts=False):
    data = rom.read_bytes()
    for mission in range(1, 10):
        level = Mission(data, wad, mission)
        camera = Camera(data, level, mission)
        try:
            bank, offset = level.spawn
            address = 0x4000 + offset
            pose = struct.unpack("<HHB", bytes(camera.gb.memory[bank, address:address + 5]))
            gb = camera.view(*pose, 1, geometry=True)
            seen = np.zeros((2, 160), dtype=bool)
            gb.button_press("right")
            for _ in range(150):
                gb.tick(1, True)
                page = (gb.memory[0xff40] >> 3) & 1
                rgb = gb.screen.ndarray[:112, :, :3]
                # A column shows scenery if its pixels are not all a single
                # shade. A permanent gutter stays flat while the player turns.
                seen[page] |= np.any(rgb != rgb[:1], axis=(0, 2))
                if seen.all():
                    break
            assert seen.all(), (mission, "unpainted LCD columns", np.where(~seen))
            if check_posts and mission in (1, 5):
                check_release(camera, pose, mission)
        finally:
            camera.gb.stop(save=False)
    print("All 160 LCD columns showed scenery on both pages in all nine mission starts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--check-posts", action="store_true",
                        help="Check that the motion renderer restores native detail on release")
    args = parser.parse_args()
    check(args.rom, Wad(args.wad), args.check_posts)
