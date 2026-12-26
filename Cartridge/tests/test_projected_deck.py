"""Compare world-projected cells with the cached scene on the same cartridge."""

import argparse
import io
from pathlib import Path

import numpy as np
from pyboy import PyBoy
from test_cartridge import position

from deck import DECK_IDS, project_deck
from test_episode_consistency import Camera, Mission, Wad
from test_fast_colors import check_live_tiles
from view_modes import SHARED, TITLE_CYCLE
from wall_views import generate, tables

# Same per-column viewing angles as the rapid ray caster, in turns / 256.
RAYS = [
    -31,
    -29,
    -26,
    -23,
    -20,
    -17,
    -14,
    -10,
    -6,
    -2,
    2,
    6,
    10,
    14,
    17,
    20,
    23,
    26,
    29,
    31,
]
STRIPS = {
    0: (48, 48, 48),
    2: (112, 112, 112),
    5: (0, 96, 96),
    6: (96, 96, 96),
    7: (64, 64, 48),
}


def project_walls(gb, target, yaw, atlas, angles, coverage):
    """Resolve each post from the two source samples, before the switch pass."""
    page_id = gb.memory[0xC2DB]
    assert page_id in (2, 3)

    def row(addr):
        return gb.memory[page_id, addr : addr + 20]

    # The atlas coexists with the HUD. Hidden world actors can't borrow these tiles.
    assert bytes(gb.memory[0, 0x9300:0x9500]) == atlas[:512]
    assert bytes(gb.memory[0, 0x9600:0x9800]) == atlas[512:]
    addresses = np.frombuffer(bytes(gb.memory[page_id, 0xD480:0xD4A8]), "<u2")
    material, phase, faces = row(0xD4A8), row(0xD4C0), row(0xD4E0)
    depth = np.frombuffer(bytes(gb.memory[0xC1B8:0xC208]), "<u2")[::2]
    total = 0
    for x, face in enumerate(faces):
        if not face:
            continue
        z = face % 128
        distance = z if z < 64 else 2 * z - 64 if z < 96 else 4 * z - 256
        assert distance * 4 == depth[x], (x, z, depth[x])
        group = 0 if z < 34 else 1 if z < 64 else 2
        style = material[x] // 5
        base = STRIPS.get(style, (0, 0, 0))[group]
        if not base:
            continue
        bearing = ((yaw + RAYS[x] + 4) // 8 + (8 if face >= 128 else 0)) % 32
        strip = angles[group, bearing, phase[x] // 8 % 8]
        addr = int(addresses[x])
        bank = 3 if addr == 0xA700 + 28 * x else 1
        assert bank == 3 or 0xB404 <= addr <= 0xBBE4 and addr % 32 == 4
        src = gb.memory[bank, addr : addr + 28]
        for y in range(14):
            pair = 16 * src[2 * y] + src[2 * y + 1]
            if pair not in (0x14, 0x15, 0x34, 0x35, 0x44, 0x45, 0x54, 0x55):
                continue
            target[0, y, x] = base + int(strip) + y % 4
            target[1, y, x] &= 7
            coverage.add((bank, group, bearing, face >> 7, int(strip)))
            total += 1
    return total


def page(gb):
    start = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
    return np.array([gb.memory[b, start : start + 448] for b in (0, 1)]).reshape(
        2, 14, 32
    )[:, :, :20]


def check_mode_changes(data, art):
    """Enter via the live map, cycle all renderers and return to Textured Play."""
    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=False, cgb=True)

    def press(key, ticks):
        gb.button(key, delay=9)
        gb.tick(ticks, True)

    try:
        gb.set_emulation_speed(0)
        gb.tick(240, True)
        press("start", 249)
        assert gb.memory[0xC2FF] == SHARED and gb.memory[0xC1A4] == 1
        start = position(gb)
        for mode in TITLE_CYCLE[1:] + (SHARED, 7):
            press("start", 245)
            assert gb.memory[0xC1A4] != 1
            press("a", 60)
            assert gb.memory[0xC2FF] == mode
            press("start", 495 if mode in (0, 1, 3) else 250)
            assert gb.memory[0xC1A4] == 1 and gb.memory[0xFF40] & 128
            assert gb.memory[0xC2FF] == mode and position(gb) == start
            loaded = bytes(gb.memory[0, 0x9300:0x9500] + gb.memory[0, 0x9600:0x9800])
            assert (loaded == art) == (mode == 7)
        press("up", 80)
        assert position(gb) != start
    finally:
        gb.stop(save=False)


def check(rom, wad):
    data = rom.read_bytes()
    art, angles = tables()
    assert art in data and angles in data
    inc = (
        Path(__file__).resolve().parents[1]
        / "plugins/phobos/engine/include/wall_views.inc"
    )
    assert inc.read_text() == generate()
    angles = np.frombuffer(angles, np.uint8).reshape(3, 32, 8)
    coverage = set()
    walls = 0
    tiles, blocks = project_deck()
    assert len(blocks) == 32 and all(len(b) == 10368 and b in data for b in blocks)
    assert DECK_IDS == [4, 6, 7, 8, *range(17, 32), *range(80, 88)]
    atlas = [bytes([255, 0]) * 8, bytes([0, 255]) * 8] + [tiles[i] for i in DECK_IDS]
    # Textured Play shifts floor colors from inks 1/2 down to 0/1.
    for i in [1, *range(15, 29)]:
        atlas[i] = bytes(v for bit in atlas[i][1::2] for v in (bit, 0))
    fixture = Wad(wad)
    m = Mission(data, fixture, 1)
    cam = Camera(data, m, 1, sound=False, readiness_refreshes=900)
    seen = set()
    flips = set()
    poses = 0
    total = 0
    try:
        for x, y in [
            (1856, 1616),
            (2936 - m.ox, m.oy + 3232),
            (3024 - m.ox, m.oy + 3278),
            (120 - m.ox, m.oy + 3232),
            (405 - m.ox, m.oy + 3232),
        ]:
            for yaw in (0, 2, 18, 28, 45, 64, 96, 126, 128, 165, 192, 254):

                def observe(mode):
                    gb = cam.view(x, y, yaw, mode, hidden=range(len(m.actors)))
                    assert gb.memory[0xC2FF] == mode
                    if mode == 7:
                        assert bytes(gb.memory[1, 0x8E30:0x9000]) == b"".join(atlas)
                    return page(gb)

                before = observe(5)
                after = observe(7)
                # Reconstruct the physical address without consulting the game's scratch copy.
                sign = -1 if yaw >= 128 else 1
                phase = (sign * ((x + 4) // 8)) % 8 + 8 * ((sign * ((y + 8) // 16)) % 4)
                offset = 128 + 160 * (phase + 32 * ((yaw // 2) % 2))
                block = blocks[(yaw // 4) % 32]
                code = np.frombuffer(block, np.uint8, 160, offset).reshape(8, 20)
                target = before.copy()
                for row in range(8):
                    y0 = row if row < 4 else row + 6
                    t, a = before[:, y0]
                    mask = (a & 8 == 0) & (
                        (t == 148)
                        | ((t >= 153) & (t <= 206))
                        | ((t >= 233) & (t <= 249))
                    )
                    idx = code[row, mask]
                    assert np.all((idx & 31) <= 28)
                    seen.update((idx & 31).tolist())
                    flips.update((idx & 96).tolist())
                    total += len(idx)
                    target[0, y0, mask] = (idx & 31) + 227
                    target[1, y0, mask] = (a[mask] & 7) | 8 | (idx & 96)
                walls += project_walls(cam.gb, target, yaw, art, angles, coverage)
                np.testing.assert_array_equal(
                    after, target, err_msg=f"pose {x},{y},{yaw}"
                )
                poses += 1
    finally:
        cam.gb.stop(save=False)
    banks, scales, headings, axes, patterns = map(set, zip(*coverage))
    assert banks == {1, 3} and scales == {0, 1, 2} and axes == {0, 1}
    assert patterns == {0, 4, 8, 12} and len(headings) >= 20 and walls > 300
    print(
        f"{walls} wall cells, {len(headings)} bearings, both axes and both source banks"
    )
    check_mode_changes(data, art)
    live = check_live_tiles(data, art, projected=True)
    print(f"Wall restoration during combat: {live}")
    assert total > 800 and len(seen) >= 20 and flips == {0, 32, 64, 96}
    print(
        f"{poses} poses, {total} projected cells, {len(seen)} patterns and all four flips"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    check(**vars(parser.parse_args()))
