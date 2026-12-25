"""Compare world-projected cells with the cached scene on the same cartridge."""

import argparse
from pathlib import Path

import numpy as np

from deck import DECK_IDS, project_deck
from test_episode_consistency import Camera, Mission, Wad


def page(gb):
    start = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
    return np.array([gb.memory[b, start : start + 448] for b in (0, 1)]).reshape(
        2, 14, 32
    )[:, :, :20]


def check(rom, wad):
    data = rom.read_bytes()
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
                np.testing.assert_array_equal(
                    after, target, err_msg=f"pose {x},{y},{yaw}"
                )
                poses += 1
    finally:
        cam.gb.stop(save=False)
    assert total > 800 and len(seen) >= 20 and flips == {0, 32, 64, 96}
    print(
        f"{poses} poses, {total} projected cells, {len(seen)} patterns and all four flips"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    check(**vars(parser.parse_args()))
