"""Check shoreline composition beyond Hangar's original screenshot fixture.

These cameras cover 32 independently selected positions on Hangar's source
dry sectors, both shores in Command Control, and Central Processing's lower
shore. Expected surfaces come directly from original WAD linedefs, sidedefs,
sector heights and camera rays, without consulting native wall depths.
"""

import argparse
from pathlib import Path

import numpy as np

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, expand, finish_pages
from test_shore_visibility import dry_pixels
from test_walls import Reference, name


# Each position is viewed at its stated heading and sixteen angle units right.
# The first map's positions were selected from exact Doom BSP interior cells
# with a fixed seed. They span both original path sectors rather than one room.
CAMERAS = {
    1: ((2968, -3896, 192), (3016, -3800, 176), (3016, -3864, 80),
        (2984, -3816, 48), (3032, -3816, 16), (2968, -3016, 64),
        (3064, -3592, 48), (3032, -3688, 112), (3032, -3768, 64),
        (2952, -2968, 128), (3080, -3032, 64), (2968, -3656, 192),
        (2888, -3016, 176), (3000, -3608, 128), (2952, -3608, 208),
        (3176, -3416, 0), (3160, -3352, 192), (2936, -3048, 208),
        (3016, -3832, 128), (2872, -3224, 0), (3144, -3608, 96),
        (3128, -3368, 32), (2952, -3128, 16), (3064, -3544, 144),
        (3000, -3144, 16), (3112, -3480, 32), (2968, -3848, 208),
        (3000, -3848, 176), (3032, -3000, 96), (3144, -3320, 144),
        (3208, -3368, 240), (3032, -3800, 96)),
    4: ((680, -296, 17), (680, -536, 239), (936, -296, 61),
        (936, -536, 195), (1192, -296, 110), (1192, -536, 146)),
    6: ((-1080, -1800, 98), (-1096, -1816, 99), (-1016, -1880, 115),
        (-1176, -1720, 78), (-840, -1880, 120)),
}
DRY_SECTORS = {1: {56, 60}, 4: {96, 97}, 6: {169, 180}}
MODES = (1, 0, 3)


def original_surfaces(reference, pose, eye, dry_sectors):
    """Return independently visible dry floor, liquid, and opaque geometry."""
    x, y, yaw = pose
    dry = np.zeros((112, 160), dtype=bool)
    wet, opaque = dry.copy(), dry.copy()
    for col in range(160):
        hits = reference.intersections((x, y), yaw, (col-.5)/2)
        for row in range(60, 112):
            for depth, _, floor, ceil, next_floor, next_ceil, far, side, _, _ in hits:
                z = eye - (row+.5-56)*depth/(160*112/168)
                if z < floor:
                    sector = side[-1]
                    dry[row, col] = sector in dry_sectors
                    wet[row, col] = name(reference.sectors[sector][2]).startswith(
                        ("NUK", "SLIME"))
                    break
                if z >= ceil or far == 65535 or z > next_ceil or z < next_floor:
                    opaque[row, col] = True
                    break
    return dry, wet, opaque


def check(rom, wad):
    data = rom.read_bytes()
    checked = 0
    for number, positions in CAMERAS.items():
        level = Mission(data, wad, number)
        reference = Reference(wad, number)
        camera = Camera(data, level, number)
        try:
            for x, y, heading in positions:
                sector = int(level.raw[(level.oy-y)//16, (x-level.ox)//16])
                assert sector in DRY_SECTORS[number], (number, x, y, sector)
                eye = reference.sectors[sector][0] + 41
                for turn in (0, 16):
                    pose = x, y, (heading+turn) % 256
                    dry, wet, opaque = original_surfaces(
                        reference, pose, eye, DRY_SECTORS[number])
                    # Allow the existing eight-pixel wall silhouette footprint
                    # while retaining long four-pixel composition cracks well
                    # inside the original floor. Negative guards need only four
                    # pixels of clearance from original geometry boundaries.
                    dry &= ~expand(~dry, 8)
                    wet &= ~expand(~wet, 4)
                    opaque &= ~expand(~opaque, 4)
                    for mode in MODES:
                        gb = camera.view(x-level.ox, level.oy-y, pose[2], mode,
                                         hidden=range(level.objects))
                        clear_actors(gb)
                        finish_pages(gb)
                        shown = dry_pixels(gb)
                        args = number, pose, mode
                        missing = int(np.count_nonzero(dry & ~shown))
                        assert missing <= max(8, int(dry.sum()*.03)), (
                            "Shore composition damaged an original dry interior",
                            args, missing, int(dry.sum()))
                        spilled = int(np.count_nonzero(wet & shown))
                        assert spilled <= max(4, int(wet.sum()*.01)), (
                            "Dry shoreline filled an original liquid interior", args, spilled)
                        erased = int(np.count_nonzero(opaque & shown))
                        assert erased <= max(4, int(opaque.sum()*.01)), (
                            "Dry shoreline erased original opaque geometry", args, erased)
                        checked += 1
        finally:
            camera.gb.stop(save=False)
    print(f"All {checked} shoreline views across E1M1, E1M4 and E1M6 preserved "
          "dry interiors, liquid and opaque geometry in all three modes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    args = parser.parse_args()
    check(args.rom, Wad(args.wad))
