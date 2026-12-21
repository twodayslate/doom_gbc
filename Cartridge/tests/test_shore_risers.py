"""Retain the vertical banks separating Doom's dry paths from lower liquid.

The fixture records visible lower-wall faces from the original PC renderer:
NUKAGE3 is the near sector and higher FLOOR5_2 is the far sector. The capture
changes only a surface-label buffer, not geometry or rendered artwork. Apply
fixtures/pc-shore-riser-capture.patch after pc-surface-capture.patch to reproduce
the eight camera poses stored in the fixture. All Things except the player
were disabled; original projection, heights and occlusion were retained.
"""

import argparse
from pathlib import Path

import numpy as np

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, expand, finish_pages
from test_shore_episode import original_surfaces, DRY_SECTORS
from test_walls import Reference


FIXTURE = Path(__file__).parent / "fixtures/pc-shore-risers.npz"
MODES = (1, 0, 3)


def riser_pixels(gb):
    """Read the displayed native bank ink, independent of wall-depth arrays."""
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
    return ((attr & 7) == 6) & (ink == 1)


def check(rom, wad):
    data = rom.read_bytes()
    with np.load(FIXTURE) as fixture:
        numbers = fixture["missions"].copy()
        poses, masks = fixture["cameras"].copy(), fixture["native"].copy()
    assert len(poses) == 8 and any(
        number == 4 and tuple(pose) == (680, -296, 33)
        for number, pose in zip(numbers, poses))
    checked = 0
    worst = 1.0
    for number in sorted(set(map(int, numbers))):
        level = Mission(data, wad, number)
        reference = Reference(wad, number)
        camera = Camera(data, level, number)
        try:
            for i in np.flatnonzero(numbers == number):
                x, y, yaw = map(int, poses[i])
                core = masks[i] & ~expand(~masks[i], 3)
                assert core.sum() >= 64, (number, (x, y, yaw), int(core.sum()))
                sector = int(level.raw[(level.oy-y)//16, (x-level.ox)//16])
                _, wet, _ = original_surfaces(reference, (x, y, yaw),
                    reference.sectors[sector][0]+41, DRY_SECTORS[number])
                wet &= ~expand(~wet, 3)
                for mode in MODES:
                    gb = camera.view(x-level.ox, level.oy-y, yaw, mode,
                                     hidden=range(level.objects))
                    clear_actors(gb)
                    finish_pages(gb)
                    shown = riser_pixels(gb)
                    matched = int(np.count_nonzero(core & shown))
                    coverage = matched/int(core.sum())
                    args = number, (x, y, yaw), mode
                    assert coverage >= .95, (
                        "Original vertical bank became liquid or flat ground", args,
                        matched, int(core.sum()), round(coverage, 3))
                    false_riser = int(np.count_nonzero(wet & shown))
                    assert false_riser <= max(4, int(wet.sum()*.01)), (
                        "Bank shading covered independently visible liquid", args, false_riser)
                    worst = min(worst, coverage)
                    checked += 1
        finally:
            camera.gb.stop(save=False)
    print(f"All {checked} original-PC bank views preserved vertical height in "
          f"all three modes; worst interior coverage {worst:.1%}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    args = parser.parse_args()
    check(args.rom, Wad(args.wad))
