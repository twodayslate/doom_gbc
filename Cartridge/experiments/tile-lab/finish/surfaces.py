"""Procedural surface templates for the existing 240-slot shared library."""

import numpy as np
from shared import SLOTS

# Reserved slots avoid every pattern used by the initial dense map.
# fmt: off
SLOTS_FREE = (
    29, 32, 33, 35, 37, 40, 48, 51, 55, 56, 57, 59,
    60, 61, 63, 65, 69, 71, 73, 75, 76, 79, 81, 82,
    83, 85, 86, 87, 88, 89, 90, 91, 97, 98, 99, 101,
    102, 104, 109, 110, 111, 115, 116, 121, 122, 123, 126, 130,
    135, 139, 140, 141, 144, 145, 148, 149, 150, 151, 152, 154,
    159, 162, 163, 166, 167, 168, 170, 171, 173, 175, 178, 180,
    182, 185, 189, 194, 195, 196, 205, 207, 208, 209, 210, 211,
    213, 217, 222, 226, 227, 228, 229, 230, 231, 232, 233, 235,
    238, 239,
)
# fmt: on


def packbits(tile):
    t = np.asarray(tile, dtype="u1")
    return np.packbits(np.stack([t & 1, t >> 1], axis=1), axis=2).reshape(16)


def decorate(atlas, grid):
    """Insert deduplicated patterns and return the explicit material mappings."""
    filled = {}
    overrides = {}

    def put(p, t, row, palette=None):
        if isinstance(row, str):
            row = np.array([list(s) for s in row.split()], "u1")
        row = np.asarray(row)
        assert row.shape == (8, 8) and row.min() >= 0 and row.max() < 4
        dest = p % 6 if palette is None else palette
        assert dest != 3 or not np.any(row == 3), "blue keycard ink reserved"
        r = packbits(row)
        key = r.tobytes()
        if key not in filled:
            if len(filled) == len(SLOTS_FREE):
                raise ValueError("No room for more shared patterns")
            index = SLOTS_FREE[len(filled)]
            filled[key] = index
            atlas[index] = r
        bank, tile = SLOTS[filled[key]]
        assert (p, t) not in overrides
        overrides[p, t] = tile, bank | dest

    # Each 32-pixel-high panel has four phases along the wall.
    # The incoming phase and tangent pick the strip before this lookup.
    for st in (48, 64, 96, 112):
        for phase in range(4):
            a = np.full((32, 8), 1, "u1")
            # The vertical groove appears only on the front strip.
            if phase == 0:
                a[:, 0] = 0
                a[:, 1] = 2
                a[7:23, 1] = 1
                a[5:26, 5] = 0
                a[6:24, 6] = 2
                a[5, 4] = 0
                a[25, 4] = 0
                a[7:22, 6] = 1
            if phase == 1:
                a[8:15:3, 0:5] = 0
                a[9:16:3, 0:4] = 2
                a[:, 6] = 0
                a[18:24, 7] = 2
            if phase == 2:
                a[29:31] = 0
                a[30] = 1
                a[28, 3:6] = 2
                a[27, 2] = 2
            if phase == 3:
                a[:, 1] = 0
                a[29] = 0
                a[27:29, 2] = 2
            if phase in (0, 1):
                a[30:] = 0
                a[1] = 2
            if st == 112:
                a[0] = 1
                a[30] = 1
                a[5:17] = 1
                a[6:26, 1] = 0
                a[23:25] = 0
                a[25] = 2
                a[29:] = 1
                if phase == 3:
                    a[:, 1] = 1
            for j in range(4):
                pg = {48: [5], 64: [2, 5], 96: [2, 1, 5], 112: [0]}[st]
                for p in pg:
                    put(
                        p,
                        st + phase * 4 + j,
                        a[j * 8 : j * 8 + 8],
                        1 if p == 2 and st == 96 else p,
                    )
    # Metal and light bank, raised strip
    put(2, 140, "12222222 " * 8, 1)
    put(2, 150, "01111112 " * 8)
    put(
        2,
        143,
        "11111111 11111111 11111111 11111111 11111111 11111111 22222222 00000000",
    )
    put(8, 7, "22222222 22222222 22222222 22222222 33333333 33333333 33333333 33333333")
    put(
        8, 78, "22222222 33333333 33333333 33333333 33333333 33333333 33333333 22222222"
    )
    # Door bright trim, darker recess and lower edge.
    put(8, 6, np.full((8, 8), 1))
    put(
        8, 24, "22222222 11111111 11111111 11111111 11111111 11111111 11111111 00000000"
    )
    put(
        8, 25, "11111111 11111111 00000000 00000000 22222222 11111111 11111111 11111111"
    )
    put(
        8,
        79,
        "01222210 01222210 01222210 01222210 01222210 01222210 01222210 00000000",
        1,
    )
    put(
        8,
        80,
        "01222210 01222210 01222210 01111110 01000010 01111110 01222210 01222210",
        1,
    )
    put(
        8,
        82,
        "01222210 01222210 00000000 00000000 01222210 01222210 01222210 01222210",
        1,
    )
    put(
        7, 26, "00000000 00003333 00033330 00333300 03333000 33330000 33300003 00000000"
    )
    # stair edges and curved skirting
    put(
        7, 49, "33333333 22222222 11111111 00000000 11111111 11111111 11111111 11111111"
    )
    put(
        7, 19, "22222222 22222222 22222222 22222222 33333333 22222222 11111111 00000000"
    )
    put(7, 63, np.full((8, 8), 2))
    put(7, 17, np.full((8, 8), 2))
    # Distant recesses and contact shadows.
    put(8, 5, np.full((8, 8), 0), 5)
    put(11, 28, np.full((8, 8), 0), 2)
    put(11, 27, np.full((8, 8), 1), 2)
    put(11, 52, np.full((8, 8), 0), 5)
    put(
        11,
        95,
        "01011111 10111111 11111111 11111111 11111111 11111111 11111111 11111111",
        1,
    )
    put(11, 6, np.full((8, 8), 1), 1)
    put(
        11,
        24,
        "11111111 11111111 11111111 11111111 11111111 11111111 11111111 00000000",
        5,
    )
    put(
        11,
        74,
        "11111111 11111111 10000001 11111111 10000001 11111111 11111111 00000000",
        5,
    )
    put(7, 91, np.full((8, 8), 1), 1)
    put(7, 109, np.full((8, 8), 1), 1)
    put(7, 3, "01222221 " * 8, 1)
    put(7, 55, "01122221 " * 8, 1)
    put(
        7,
        66,
        "22222222 22222222 22222222 22222222 33333333 22222222 11111111 00000000",
        1,
    )
    put(
        6, 50, "11111111 11111111 11222222 11222222 11111111 11111111 11111111 11111111"
    )
    put(11, 17, np.full((8, 8), 1), 5)
    # Let the existing blue floor recede behind the cabinet profiles.
    put(
        3,
        149,
        "11111111 11111111 11111111 11111111 11111111 11111111 11111111 11111111",
    )
    # Keep the original horizontal split in a two-material boundary.
    put(
        8,
        89,
        "00000000 00000000 00000000 00000000 11111111 11111111 11111111 11111111",
        5,
    )
    put(
        8,
        107,
        "22222222 22222222 22222222 22222222 11111111 11111111 11111111 11111111",
        5,
    )
    put(
        7,
        120,
        "33333333 22222222 11111111 00000000 00000000 00000000 00000000 00000000",
        1,
    )

    for src in (1, 5):
        for slot in range(228, 256):
            g = grid[1, slot].copy()
            if g[5, 5] == 0 and g[4:7, 4:7].sum() == 8:
                g[5, 5] = 1
            if src == 1:
                put(6 + src, slot, g + 1)
            elif slot == 228 or slot >= 242:
                put(6 + src, slot, g, 5)
    # Mixed tiles at the rim of a monitor retain their original split.
    put(9, 8, "11111111 11111111 11111111 11111111 11111111 11111111 11111111 00000000")
    put(9, 9, "22222222 01111111 01111111 01111111 01111111 01111111 01111111 00000000")
    put(
        9, 10, "11111111 11111111 11111111 11111111 11111111 11111111 11111111 00000000"
    )

    # Four narrow segments per strip. The side of a monitor has a graphite
    # upright and the first and last rows have a horizontal metal rail.
    for column in range(4):
        for row in range(4):
            phase = 4 * column + row
            glass = np.full((8, 8), 1, "u1")
            if row == 0:
                glass[:2] = 2
                glass[2] = 0
            if row == 3:
                glass[5:] = 0
                if column == 1:
                    glass[6, 1:3] = 2
                    glass[6, 5] = 2
            if column == 0:
                glass[:, :2] = 2
                glass[:, 2] = 0
            put(3, 16 + phase, glass, 3)
            put(5, 16 + phase, glass, 3)
            frame = np.full((8, 8), 1, "u1")
            if row == 0:
                frame[0] = 2
            if row == 3:
                frame[7] = 0
            if column == 0:
                frame[:, 0] = 0
                frame[:, 1] = 2
            elif column == 3:
                frame[:, 6:] = 0
            elif column == 1 and row == 1:
                frame[3:5, 2:6] = 0
                frame[5, 2:6] = 2
            if row == 2 and column == 1:
                frame[2:7, 2:7] = 2
                frame[1:6, 3:6] = 0
            if row == 3:
                frame[-2:] = 0
            put(2, 80 + phase, frame, 2)

    # The shadow and lintel above an instrument recess are exclusive
    # to that material. Keep the blue key's fourth color unused.
    put(
        11,
        57,
        "11111111 11111111 11111111 00000000 22222222 22222222 00000000 11111111",
        3,
    )
    put(
        11,
        31,
        "22222222 22222222 00000000 11111111 11111111 11111111 11111111 11111111",
        3,
    )
    return overrides
