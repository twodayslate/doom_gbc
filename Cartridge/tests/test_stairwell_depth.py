"""Compare the Hangar landing and the objects behind its crest with PC Doom."""

import argparse
from pathlib import Path

import numpy as np

from benchmark_flat_depth import native_surfaces
from test_episode_consistency import Camera, Mission, ROOT, Wad, position

FIXTURE = Path(__file__).parent / "fixtures/pc-stairwell.npz"
POSITIONS = (550, 405, 325, 275, 235, 218, 207, 195, 182, 163, 145, 120, 100, 65, -25)
POSES = [(x, y, 128) for y in (-3232, -3216, -3248) for x in POSITIONS]
# Turn in both directions near the crest, where two aligned armor bonuses
# can hide one another before either becomes visible over the step.
TURN_POSES = [(x, y, yaw) for x in (235, 217, 213, 185, 145, 120)
              for y in (-3232, -3207) for yaw in (112, 144)]
# IWAD coordinates. The corpse and the two bonuses are on the landing.
# The green armor is farther on, on its own higher pedestal.
THINGS = ((-96, -3296, 33), (32, -3232, 19), (-32, -3232, 19), (-224, -3232, 9))


def check_landing_shade(cam, level, mode):
    # In the IWAD all ten tile centers on each of these near rows hit
    # sector 35. The armor pedestal and its brighter alcove are farther away.
    # Read the displayed background page so the weapon cannot mask a streak.
    rows_checked = 0
    for x in (145, 120, 100):
        for y in (-3216, -3232, -3248):
            for yaw in (112, 128, 144):
                gb = cam.view(x - level.ox, level.oy - y, yaw, mode)
                page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
                shades = []
                for row in (11, 12, 13):
                    start = page + row * 32 + 5
                    tiles = gb.memory[0, start:start + 10]
                    attrs = gb.memory[1, start:start + 10]
                    assert all(a == 13 for a in attrs) and len(set(tiles)) == 1, (
                        "foreground floor streak", mode, x, y, yaw, row, tiles, attrs)
                    shades.append(tiles[0])
                    rows_checked += 1
                assert shades[0] != shades[-1], ("missing depth shading", x, y, yaw)
    return rows_checked


def check_ledge_motion(cam, level):
    # The northern edge of the armor landing runs next to a large drop.
    # A foot can still touch the landing when the center is in the low sector.
    gb = cam.view(84-level.ox, level.oy+3264, 128, 1)
    gb.button("down", 240)
    gb.tick(310, False)
    x, y = position(gb)
    assert x+level.ox > 450 and y == level.oy+3264, ("stuck leaving armor landing", x, y)
    gb.button("up", 140)
    gb.tick(140, False)
    assert position(gb)[0] < x-100, ("stuck reversing at landing", x, position(gb))

    # Approaching the tall side from below must still stop at the footprint.
    gb = cam.view(525-level.ox, level.oy+3280, 128, 1)
    gb.button("up", 240)
    gb.tick(255, False)
    x, y = position(gb)
    assert 138 <= x+level.ox <= 150 and y == level.oy+3280, ("climbed tall side", x, y)
    gb.button("down", 120)
    gb.tick(120, False)
    assert position(gb)[0] > x+100, ("stuck against tall side", x, position(gb))


def check(rom, wad, readiness_refreshes=180):
    fixture = np.load(FIXTURE)
    data = rom.read_bytes()
    level = Mission(data, wad, 1)
    cam = Camera(data, level, 1, readiness_refreshes=readiness_refreshes)
    actors = [
        next(
            i
            for i, a in enumerate(level.actors)
            if (a[0] + level.ox, level.oy - a[1], a[2]) == t
        )
        for t in THINGS
    ]
    # The upper room and its opening lie in the middle twelve screen strips.
    yy, xx = np.indices((14, 20))
    opening = (xx >= 4) & (xx < 16) & (yy < 7)
    # The weapon can be one refresh farther through its raise when an actor
    # is omitted. Exclude its foreground box from paired scene comparisons.
    world = np.ones((112, 160), dtype=bool)
    world[76:, 60:100] = False
    try:
        check_ledge_motion(cam, level)
        for mode in (1, 3, 0):
            matched = total = visible = hidden = 0
            for i, (x, y, yaw) in enumerate(POSES):
                args = (x - level.ox, level.oy - y, yaw, mode)
                gb = cam.view(*args)
                image = gb.screen.ndarray[:112, :, :3].copy()
                pc = fixture["surfaces"][i]
                if mode:
                    keep = opening & (pc != 7)
                    matched += (
                        native_surfaces(gb, False)[keep] == np.minimum(pc[keep], 4)
                    ).sum()
                    total += keep.sum()
                expected = fixture["actors"][:, i]
                if x >= 235:
                    assert not expected.any(), (x, y, expected)
                    empty = cam.view(*args, hidden=actors).screen.ndarray[:112, :, :3]
                    assert np.array_equal(image[world], empty[world]), (
                        "landing leaks onto the staircase",
                        x,
                        y,
                        mode,
                    )
                    hidden += 1
                elif expected[0] > 100:
                    empty = cam.view(*args, hidden=[actors[0]]).screen.ndarray[
                        :112, :, :3
                    ]
                    assert np.any(image[world] != empty[world]), (
                        "corpse lost in the upper room",
                        x,
                        y,
                        mode,
                    )
                    visible += 1
                elif expected[0] == 0:
                    empty = cam.view(*args, hidden=[actors[0]]).screen.ndarray[
                        :112, :, :3
                    ]
                    assert np.array_equal(image[world], empty[world]), (
                        "corpse clears the crest too early", x, y, mode
                    )
            if mode:
                assert matched / total >= 0.93, (mode, matched, total)
                print(f"Mode {mode}: {check_landing_shade(cam, level, mode)} continuous landing rows.")
            hidden_pairs = visible_pairs = 0
            for i, (x, y, yaw) in enumerate(TURN_POSES):
                args = (x - level.ox, level.oy - y, yaw, mode)
                empty = cam.view(*args, hidden=actors).screen.ndarray[:76, :, :3].copy()
                for j, actor in enumerate(actors):
                    pc_pixels, above_weapon = fixture["isolated"][j, i]
                    if pc_pixels and above_weapon < 100:
                        continue
                    others = [other for other in actors if other != actor]
                    frame = cam.view(*args, hidden=others).screen.ndarray[:76, :, :3]
                    drawn = np.any(frame != empty)
                    assert drawn == bool(pc_pixels), ("stair occlusion", THINGS[j], x, y, yaw, mode, pc_pixels)
                    hidden_pairs += not drawn
                    visible_pairs += drawn
            print(
                f"Mode {mode}: {hidden} lower views with every landing object hidden, "
                f"{visible} visible corpse checks, {hidden_pairs} hidden and {visible_pairs} visible isolated turning samples"
                + (
                    f", {matched}/{total} upper-room surface samples match PC."
                    if mode
                    else "."
                )
            )
    finally:
        cam.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--readiness-refreshes", type=int, default=180,
                        help="Explicit diagnostic startup limit; normal deadline is 180 refreshes")
    args = parser.parse_args()
    check(args.rom, Wad(args.wad), args.readiness_refreshes)
