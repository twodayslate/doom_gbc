"""Bake lit steel and warmer panel relief into Relay's existing strip lookups."""

import numpy as np

import load91
import primary119
from compile_relay import PAGE
from test_episode_consistency import Mission, Wad
from finish116 import ATLAS, BASE, LIGHT, SLOTS_ALL, colors
from native import pixels
from tint122 import LIGHTS as OLD

# The primary always uses light zero. On the bright Relay ramp, give deck
# recesses their own low tone. Steel faces move up one ink to compensate.
LIGHTS = [OLD[0], [(4, 4, 4), (5, 5, 5), (11, 11, 11), (14, 13, 12)], OLD[2]]


def pair(slot, attr):
    bank, tile = SLOTS_ALL[slot]
    return tile, bank | attr


def panels(data, table, strips):
    # Search the resident patterns, including the wall-only extension.
    # Keep the direction of the original texture, including hardware flips.
    raw = (
        np.vstack(
            [
                pixels(np.frombuffer(data, "u1", 3840, ATLAS)),
                pixels(np.frombuffer(data, "u1", load91.SIZE, load91.OFFSET)),
            ]
        )
        .reshape(-1, 8, 8)
        .astype("i4")
    )
    library = np.stack([raw, raw[:, :, ::-1], raw[:, ::-1], raw[:, ::-1, ::-1]])
    replacements = {}
    for strip in strips:
        for row in range(14):
            t, a = map(int, table[row, :, strip])
            if a & 7 != 2:
                continue
            idx = SLOTS_ALL.index((a & 8, t))
            ink = raw[idx]
            if ink.max() > 2:
                continue
            if idx not in replacements:
                # Keep narrow ribs distinct by recessing them in the warm
                # metal instead of quantizing the entire face to one color.
                if idx in (260, 261):
                    target = 4 - ink
                elif ink.min() == 0 and ink.max() == 1:
                    target = ink + 2
                else:
                    target = ink + 1
                cost = np.square(library - target).sum((2, 3))
                flip, slot = divmod(int(cost.argmin()), len(raw))
                replacements[idx] = (flip, slot)
            flip, slot = replacements[idx]
            table[row, :, strip] = pair(slot, 5 | ((a & 96) ^ (flip << 5)))


def steel(table, columns):
    # Both faces use the split 4-bit distance code from the writer. Keep
    # the original distant strips in shadow, including the stairwell.
    keys = np.arange(512)
    depth = ((keys & 3) << 2) | (keys >> 6 & 3)
    for strip in np.unique(columns):
        if depth[columns == strip].max() > 8:
            continue
        for row in range(14):
            t, a = map(int, table[row, :, strip])
            idx = SLOTS_ALL.index((a & 8, t))
            if idx in (1, 55):
                table[row, :, strip] = pair(2, 5)
            elif 4 <= idx < 18:
                # Slots 18..31 are the same splits as 4..17, one ink up.
                table[row, :, strip] = pair(idx + 14, 5 | (a & 96))
            else:
                table[row, 1, strip] = (a & ~7) | 2


FLOOR = 114 * PAGE + 0x5980


def floors(data):
    """Use the same flat classification as the primary camera compiler.

    The renderer already owns a blue floor style. Carry the extra flat
    name across the conversion to a sector index at link time.
    """
    mission = Mission(primary119.BASE.read_bytes(), Wad(primary119.WAD), 1)
    assert len(mission.sectors) == 85
    for i, sector in enumerate(mission.sectors):
        name = sector[2].rstrip(b"\0")
        if name == b"FLOOR1_1":
            assert data[FLOOR + i] == 0
            data[FLOOR + i] = 0x8C
        elif name == b"FLAT14":
            assert data[FLOOR + i] == 0x8C
        elif name == b"NUKAGE3":
            assert data[FLOOR + i] == 0x8A


def apply(data):
    floors(data)
    assert data[LIGHT : LIGHT + 24] == colors(OLD)
    data[LIGHT : LIGHT + 24] = colors(LIGHTS)
    table = np.frombuffer(data, "u1", 7168, BASE + 0x6400).reshape(14, 2, 256)
    columns = np.frombuffer(data, "u1", 4096, BASE + 0x5400).reshape(8, 512)
    assert np.array_equal(np.unique(columns[0]), np.arange(28))
    assert np.array_equal(np.unique(columns[5]), np.arange(129, 197))
    steel(table, columns[0])
    panels(data, table, np.unique(columns[5]))
    # Low olive ceiling, all four map phases. Reuse the light grain tile.
    for phase in range(4):
        j = BASE + 0x4C00 + phase * 256 + 60 * 2
        assert data[j : j + 2] == bytes((204, 0))
        data[j : j + 2] = bytes(pair(206, 0))


def verify(rom):
    """Check the full extent of the artwork edits, independent of the CPU patches."""
    import build122

    old = build122.TARGET.read_bytes()
    revised = bytearray(old)
    apply(revised)
    # Only one level of the light table, the olive ceiling and these two
    # strip families may change. Reject stray tile or palette references.
    diff = np.frombuffer(old, "u1") != np.frombuffer(revised, "u1")
    # Preserve all other sector indices and keep the four hazard flats.
    assert rom[FLOOR : FLOOR + 85] == revised[FLOOR : FLOOR + 85]
    assert diff[FLOOR : FLOOR + 85].sum() == 1
    assert rom[FLOOR : FLOOR + 85].count(0x8C) == 6
    assert rom[FLOOR : FLOOR + 85].count(0x8A) == 4
    diff[FLOOR : FLOOR + 85] = False
    diff[LIGHT + 8 : LIGHT + 16] = False
    for phase in range(4):
        j = BASE + 0x4C00 + phase * 256 + 60 * 2
        diff[j : j + 2] = False
    offset = BASE + 0x6400
    strips = diff[offset : offset + 7168].reshape(14, 2, 256)
    cells = strips.any(1)
    table = np.frombuffer(revised, "u1", 7168, offset).reshape(14, 2, 256)
    for tile, attr in table.transpose(0, 2, 1)[cells]:
        assert (attr & 8, tile) in SLOTS_ALL and attr & 7 in (2, 5)
    strips[:, :, :28] = False
    strips[:, :, 129:197] = False
    assert not diff.any()
    assert rom[LIGHT : LIGHT + 24] == colors(LIGHTS)
    assert rom[BASE + 0x4000 : BASE + 0x8000] == revised[BASE + 0x4000 : BASE + 0x8000]
    assert (
        rom[load91.OFFSET : load91.OFFSET + load91.SIZE]
        == old[load91.OFFSET : load91.OFFSET + load91.SIZE]
    )
    return dict(
        blue_floors=6,
        hazard_floors=4,
        strips=cells.any(0).sum(),
        steel=cells[:, :28].sum(),
        metal=cells[:, 129:197].sum(),
        cells=cells.sum(),
    )
