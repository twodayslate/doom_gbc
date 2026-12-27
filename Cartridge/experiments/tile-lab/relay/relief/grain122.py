"""Subtle texture on fully covered, flat-color hardware cells only."""

import numpy as np

from finish116 import ATLAS, BASE
from shared import SLOTS
from walls91 import pack

# Unused base patterns, not a new bank. Sparse two-ink clusters avoid
# high-contrast checkerboards when a floor fills the bottom of the view.
INK = {
    98: "22221122 21222222 22222221 21122222 22222112 12222222 22212222 22222221",
    151: "11111121 11211111 11112111 21111111 11111122 11221111 11111211 12111111",
    163: "00000000 01111110 01111110 00000000 00000000 01111110 01111110 00000000",
    206: "22222222 22222221 22122222 22222222 22222122 21222222 22222222 22212222",
}


def apply(data, old):
    # Check all phase, split and wall references after retuning the grid.
    for index, pattern in INK.items():
        bank, tile = SLOTS[index]
        assert not np.any((old[:, 0] == tile) & ((old[:, 1] & 8) == bank))
        for addr in (0x4600, *range(0x6400, 0x8000, 512)):
            pair = np.frombuffer(data, "u1", 512, BASE + addr).reshape(2, 256)
            assert not np.any((pair[0] == tile) & ((pair[1] & 8) == bank))
        pairs = np.frombuffer(data, "u1", 2048, BASE + 0x4C00).reshape(-1, 2).T
        assert not np.any((pairs[0] == tile) & ((pairs[1] & 8) == bank))
        at = ATLAS + 16 * index
        data[at : at + 16] = pack(
            np.array([list(row) for row in pattern.split()], "u1")
        )


def decorate(planes, tags):
    # Tag channels distinguish stone, instruments and ochre surfaces.
    # Do not run over a silhouette, a stair edge or a palette boundary.
    def replace(mask, index, palette):
        bank, tile = SLOTS[index]
        planes[:, 0][mask] = tile
        planes[:, 1][mask] = bank | palette

    stone = tags[..., 1] & ~tags[..., 2]
    rack = tags[..., 2] & ~tags[..., 1]
    path = tags[..., 1] & tags[..., 2]
    tile, attr = planes[:, 0], planes[:, 1] & 15
    replace(stone & (attr == 5) & (tile == SLOTS[2][1]), 98, 5)
    replace(stone & (attr == 5) & (tile == SLOTS[1][1]), 151, 5)
    replace(rack & (attr == 3) & (tile <= SLOTS[1][1]), 163, 3)
    replace(path & (attr == 1) & (tile == SLOTS[2][1]), 206, 1)
