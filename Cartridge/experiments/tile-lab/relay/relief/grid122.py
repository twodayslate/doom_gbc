"""Keep the recessed joints of Relay's metal panels in their midtone range."""

import numpy as np
import finish116 as f
import load91


def apply(data):
    # Only the resident wall strips in bank 118. The door, phase, split and
    # floor tables and the projection program are outside this table.
    table = np.frombuffer(data, "u1", 7168, f.BASE + 0x6400).reshape(14, 2, 256)
    columns = np.frombuffer(data, "u1", 4096, f.BASE + 0x5400).reshape(8, 512)
    strips = np.unique(columns[5])
    assert np.array_equal(strips, np.arange(129, 197))
    tiles = np.vstack(
        [
            f.pixels(np.frombuffer(data, "u1", 3840, f.ATLAS)),
            f.pixels(np.frombuffer(data, "u1", load91.SIZE, load91.OFFSET)),
        ]
    ).reshape(-1, 8, 8)
    # Keep horizontal and vertical orientation. Search only base patterns
    # already used by v121, excluding spare slots available for the primary.
    library = (
        np.stack([tiles, tiles[:, :, ::-1], tiles[:, ::-1, :], tiles[:, ::-1, ::-1]])
        .reshape(-1, 64)
        .astype("i4")
    )
    for strip in strips:
        for row in range(14):
            t, a = map(int, table[row, :, strip])
            slot = f.SLOTS_ALL.index((a & 8, t))
            ink = library[slot]
            # Thin black seams stay dark. On steel, a broad span of ink 0
            # represents the panel face. On bronze, ink 1 is the shadow.
            steel = (
                (a & 7) == 2
                and ink.min() == 0
                and ink.max() == 1
                and (ink == 0).sum() >= 12
            )
            bronze = (a & 7) == 1 and ink.min() == 1 and ink.max() == 2
            if not (steel or bronze):
                continue
            cost = ((library - (ink + 1)) ** 2).sum(1).reshape(4, -1)
            cost[:, [98, 151, 163, 206]] = 10000
            flip, idx = divmod(int(cost[:, :240].argmin()), 240)
            bank, tile = f.SLOTS_ALL[idx]
            table[row, :, strip] = tile, bank | (a & 7) | ((a & 96) ^ (flip << 5))
