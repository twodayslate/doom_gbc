"""Make a generic two-ray edge dictionary from the cartridge's material tables."""

from functools import lru_cache

import numpy as np
from finish116 import BASE
from mix117 import RAMPS, library


@lru_cache(2)
def tables(rom, threshold=4):
    inks, bank, tile, flip, rgb = library(rom)
    index = {
        (int(t), int(b | f << 5)): k
        for k, (t, b, f) in enumerate(zip(tile, bank, flip))
    }

    def shape(t, a):
        return inks[index[t, a & 0x68]]

    def code(t, a):
        p = a & 7
        value = round(float(shape(t, a).mean()))
        return 4 * RAMPS.index(p) + value

    r = rom[BASE : BASE + 0x8000]
    tags = np.full(256, 24, "u1")
    for k in range(121):
        tags[k] = code(*r[0x4C00 + k * 2 : 0x4C02 + k * 2])
    # Projected surfaces can use a different ink from a flat cap.
    # Use a neutral wall within its ramp for the edge estimate.
    for k in range(66, 121):
        p = int(tags[k]) // 4
        tags[k] = 4 * p + (0 if RAMPS[p] == 3 else 1)
    tags[148] = code(*r[0x5028:0x502A])
    tags[156] = code(*r[0x5038:0x503A])
    tags[160:184] = np.arange(24)
    rises = bytes(160 + code(r[0x4600 + i], r[0x4700 + i]) for i in range(134))
    # Prefer straight outlines, exclude sprite-only inks, and let the
    # shoreline writer retain ownership of the wet/dry regions.
    pairs = np.zeros((25, 25), "u1")
    slots = []
    for i in range(20):
        for j in range(20):
            x, y = RAMPS[i // 4], RAMPS[j // 4]
            a, b = rgb[x, i % 4], rgb[y, j % 4]
            if np.max(np.abs(a - b)) < threshold:
                continue
            target = np.repeat(np.array([a, b]), 4, axis=0)
            best = 1 << 30
            for p in dict.fromkeys((y, x)):
                error = ((rgb[p, inks] - target) ** 2).sum((1, 2, 3))
                if p == 3:
                    error[inks.max((1, 2)) == 3] = 1 << 29
                idx = int(error.argmin())
                if error[idx] < best:
                    best = error[idx]
                    winner = (int(tile[idx]), int(bank[idx] | p | flip[idx] << 5))
            if best >= 16 * int(((a - b) ** 2).sum()):
                continue
            if winner not in slots:
                slots.append(winner)
            assert len(slots) <= 122
            pairs[i, j] = 134 + slots.index(winner)
    assert set(r[0x4686:0x4700]) == set(r[0x4786:0x4800]) == {255}
    return {
        (110, 0x5A00): rises,
        (110, 0x5B00): (tags + 0x5C).tobytes(),
        (110, 0x5C00): pairs[:, tags].tobytes(),
        (118, 0x4686): bytes(k[0] for k in slots),
        (118, 0x4786): bytes(k[1] for k in slots),
    }
