"""Compare Hangar's walkway contours with independently captured PC floor masks.

The reference changes only the FLOOR5_2 flat from solid black to solid white in
two deterministic original-Doom renders. Their pixel difference identifies
visible walkable floor, including pixels immediately beside its boundary.
Actors are disabled in both references; original geometry and floor heights
are retained. The fixture samples PC pixel centers at native LCD resolution.
"""

import argparse
from pathlib import Path

import numpy as np

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, expand, finish_pages
from test_walls import Reference, floor_at


FIXTURE = Path(__file__).parent / "fixtures/pc-shore-visibility.npz"
MODES = (1, 0, 3)


def dry_pixels(gb):
    """Decode displayed LCD floor pixels, independent of the renderer's rays."""
    page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
    tiles = np.asarray(gb.memory[0, page:page+448]).reshape(14, 32)
    attrs = np.asarray(gb.memory[1, page:page+448]).reshape(14, 32)
    vram = np.asarray([gb.memory[b, 0x8000:0x9800] for b in (0, 1)])
    y, x = np.indices((112, 160))
    tile, attr = tiles[y//8, x//8], attrs[y//8, x//8]
    if not gb.memory[0xff40] & 16:
        tile = np.where(tile < 128, tile+256, tile)
    row = np.where(attr & 64, 7-y%8, y%8)
    bit = np.where(attr & 32, x%8, 7-x%8)
    bank = (attr >> 3) & 1
    address = tile*16 + 2*row
    ink = ((vram[bank, address] >> bit) & 1) | (
        ((vram[bank, address+1] >> bit) & 1) << 1)
    # The brown dry plane has its own bank/palette. A partial shoreline uses
    # color three of the liquid palette for the dry side in every view mode.
    return ((attr & 15) == 9) | (((attr & 7) == 6) & (ink == 3))


def original_wet(reference, camera):
    x, y, yaw = camera
    wet = np.zeros((112, 160), dtype=bool)
    for col in range(160):
        hits = reference.intersections((x, y), yaw, (col-.5)/2)
        for row in range(64, 112):
            wet[row, col] = floor_at(reference, hits, row+.5) == "NUKAGE3"
    return wet


def check(rom, wad):
    data = rom.read_bytes()
    level = Mission(data, wad, 1)
    reference = Reference(wad)
    camera = Camera(data, level, 1)
    with np.load(FIXTURE) as fixture:
        poses, masks = fixture["cameras"].copy(), fixture["native"].copy()
    # Preserve the user's exact screenshot as the first failure reproduction.
    order = sorted(range(len(poses)), key=lambda i: tuple(poses[i]) != (3024, -3278, 28))
    wet = {i: original_wet(reference, tuple(map(int, poses[i]))) for i in order}
    checked = 0
    worst = 0
    try:
        for mode in MODES:
            for i in order:
                x, y, yaw = map(int, poses[i])
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode,
                                 hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                shown = dry_pixels(gb)
                expected = masks[i]
                args = (mode, x, y, yaw)

                # Dilating the native result hides one-pixel cracks extending
                # from a projected shared vertex through the entire walkway.
                # Erode only the independent PC mask, then inspect native
                # background pixels without filling any of their holes. The
                # decoder excludes OAM, so the wider native gun needs no mask.
                interior = expected & ~expand(~expected, 2)
                interior[:64] = False
                holes = interior & ~shown
                assert int(holes.sum()) <= 4, (
                    "Liquid crack inside the original dry walkway", args,
                    int(holes.sum()), np.argwhere(holes).tolist())

                # Measure the actual first visible dry pixel in each column.
                # Retain boundary pixels: interior-only sampling concealed the
                # 18-pixel rectangular notch in the reported screenshot.
                delays = []
                for col in range(100, 156):
                    source = np.flatnonzero(expected[64:112, col])
                    if len(source) < 4:
                        continue
                    start = int(source[0])+64
                    actual = np.flatnonzero(shown[max(64, start-3):112, col])
                    actual_start = int(actual[0])+max(64, start-3) if len(actual) else 112
                    delays.append(actual_start-start)
                assert len(delays) >= 8, ("No independently visible walkway edge", args)
                late = max(delays)
                assert late <= 3, ("Walkway boundary has a rectangular notch", args, late)
                worst = max(worst, late)

                visible = expected.copy()
                visible[:64] = False
                visible[75:, 62:96] = False  # Native weapon is wider than the PC weapon.
                covered = expand(shown, 2)
                missed = int(np.count_nonzero(visible & ~covered))
                assert missed <= max(4, int(visible.sum()*.01)), (
                    "Original walkable floor is missing", args, missed, int(visible.sum()))

                # Keep the negative side honest: improving the path cannot
                # fill known liquid interiors or erase the foreground walls.
                liquid = wet[i] & ~expand(~wet[i], 2)
                liquid[75:, 62:96] = False
                false_dry = int(np.count_nonzero(shown & liquid))
                assert false_dry <= max(4, int(liquid.sum()*.01)), (
                    "Walkway spilled into the original liquid", args, false_dry)
                assert not shown[40:60, 16:144].any(), (
                    "Walkway erased an opaque foreground wall", args)
                checked += 1
    finally:
        camera.gb.stop(save=False)
    print(f"All {checked} walkway views match PC floor contours within three LCD pixels; "
          f"worst delayed boundary {worst}px, with liquid and wall guards intact.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    args = parser.parse_args()
    check(args.rom, Wad(args.wad))
