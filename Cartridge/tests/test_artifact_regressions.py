"""Match five Episode One artifact reproductions to original Doom geometry."""

import argparse
from pathlib import Path

import numpy as np

from benchmark_flat_depth import native_surfaces
from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_walls import Reference

MODES = (0, 1, 3)
ANGLES = (250, 0, 6)
FIXTURE = Path(__file__).parent / "fixtures/pc-audited-ceilings.npz"


def tiles(gb):
    page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
    return np.asarray(gb.memory[0, page:page + 448]).reshape(14, 32)[:, :20]


def check_pillar(view, level):
    hidden = set(range(level.objects))
    pillar = next(i for i, (x, y, kind, _) in enumerate(level.actors)
                  if (x + level.ox, level.oy - y, kind) == (2160, -96, 27))
    for mode in MODES:
        for x, y, yaw in [(2584, 168, a) for a in (122, 128, 134)] + [(2224, -96, 128)]:
            args = (x, y, yaw, mode)
            scene = view(*args, hidden=hidden - {pillar}).screen.ndarray[:112, :, :3].copy()
            empty = view(*args, hidden=hidden).screen.ndarray[:112, :, :3]
            changed = (scene != empty).any(axis=2)
            changed[75:, 62:96] = False  # Exclude the player's animated gun.
            visible = changed.sum()
            assert (visible == 0 if x == 2584 else visible > 1000), (args, visible)


def check_stairs(view, reference):
    col = 9
    for x, y, sector in ((216, 840, 83), (248, 832, 85)):
        eye = reference.sectors[sector][0] + 41
        for yaw in ANGLES:
            expected = []
            for depth, _, floor, _, far_floor, _, _, side, _, _ in reference.intersections(
                    (x, y), yaw, col * 4 + 1.5):
                if depth < 220 and far_floor > floor and side[3].startswith(b'STEP'):
                    row = 56 + (eye - far_floor) * (160 * 112 / 168) / depth
                    if 0 <= row < 112:
                        expected.append(row)
            assert len(expected) == (4 if x == 216 else 2)
            for mode in MODES:
                column = tiles(view(x, y, yaw, mode))[:, col]
                edges = [r * 8 + int(tile) - base for r, tile in enumerate(column)
                         for base in (124, 140) if base <= tile < base + 8]
                assert len(edges) == len(expected) and all(
                    abs(a - b) <= 2 for a, b in zip(sorted(edges), sorted(expected))
                ), (x, y, yaw, mode, expected, edges)


def check_ceiling(view, mission, reference):
    # Original software renderer, 320x168. Each stored tile center has
    # indoor ceiling over more than 91% of its corresponding source block.
    x, y, base_yaw = (1432, 1160, 0) if mission == 9 else (-8, 1032, 64)
    for offset, mask in zip((-6, 0, 6), reference):
        for mode in MODES:
            gb = view(x, y, (base_yaw + offset) % 256, mode)
            if mode:
                classes = native_surfaces(gb, False)
                forbidden = 3 if mission == 9 else 4  # Sky peaks or an upper wall.
            else:
                page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
                attrs = np.asarray(gb.memory[1, page:page + 448]).reshape(14, 32)[:, :20]
                classes = attrs & 15
                forbidden = 8 if mission == 9 else 3  # Textured sky or blue wall artwork.
            assert not np.any(classes[mask] == forbidden), (mission, offset, mode)


def walk_stairs(view, level):
    for mode in MODES:
        gb = view(216, 840, 0, mode)
        for button, destination in (("up", 360), ("down", 224)):
            gb.button_press(button)
            for _ in range(240):
                gb.tick(1, True)
                x = int.from_bytes(gb.memory[0xc182:0xc184], "little") + level.ox
                if (x >= destination if button == "up" else x <= destination):
                    break
            else:
                raise AssertionError(("blocked staircase", mode, button, x))
            gb.button_release(button)
            gb.tick(75, True)  # Let momentum, the eye and both background pages settle.
            front = gb.memory[0xc2db]
            base = 8 * int.from_bytes(gb.memory[front, 0xd524:0xd526], "little", signed=True)
            expected = 56 if button == "up" else 8
            assert base == level.sectors[gb.memory[0xccf8]][0] == expected, (mode, button, base)


def check(rom, wad):
    data = rom.read_bytes()
    with np.load(FIXTURE) as ceilings:
        for mission in (2, 5, 9):
            level = Mission(data, wad, mission)
            cam = Camera(data, level, mission)
            try:
                def view(x, y, angle, mode, hidden=range(level.objects)):
                    return cam.view(x - level.ox, level.oy - y, angle, mode, hidden=hidden)

                if mission in (2, 9):
                    check_ceiling(view, mission, ceilings[f'e1m{mission}'])
                if mission == 9:
                    check_pillar(view, level)
                if mission == 5:
                    check_stairs(view, Reference(wad, mission))
                    walk_stairs(view, level)
                    for mode in (1, 3):
                        strip = tiles(view(504, -24, 0, mode))[:5, 8:11]
                        assert (strip == strip[:, :1]).all(), ("ceiling seam", mode, strip)
            finally:
                cam.gb.stop(save=False)
    print("All five visual regressions passed, including the unobstructed pillar and both stair approaches.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    args = parser.parse_args()
    check(args.rom, Wad(args.wad))
