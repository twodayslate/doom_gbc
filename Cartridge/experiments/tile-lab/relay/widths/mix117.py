"""Fit a balanced sub-tile join to the resident Game Boy Color tiles."""

from functools import lru_cache

import numpy as np
from finish116 import ATLAS, SLOTS_ALL, load91, pixels, variants
from shared import NATIVE_COLORS

RAMPS = (0, 1, 2, 3, 5, 6)


def library(rom):
    raw = rom[ATLAS : ATLAS + 3840] + rom[load91.OFFSET : load91.OFFSET + load91.SIZE]
    inks = variants(pixels(np.frombuffer(raw, "u1"))).reshape(-1, 8, 8).astype("i4")
    bank, tile = np.tile(np.array(SLOTS_ALL).T, 4)
    flip = np.repeat(np.arange(4), len(SLOTS_ALL))
    colors = np.frombuffer(rom, "<u2", 20, ATLAS + 3840).reshape(5, 4)
    rgb = np.zeros((8, 4, 4), "i4")
    rgb[NATIVE_COLORS, :, :3] = (colors[:, :, None] >> [0, 5, 10]) & 31
    rgb[6] = [[3, 3, 2, 0], [8, 6, 4, 0], [1, 5, 1, 24], [2, 8, 1, 24]]
    return inks, bank, tile, flip, rgb


def representatives(inks):
    # Four constant levels and horizontal/vertical crests. Use the
    # whole tile for the fit so inner samples contribute at every level.
    y, x = np.indices((8, 8))
    shapes = np.array(
        [*(np.full((8, 8), i) for i in range(4)), x < 4, x >= 4, y < 4, y >= 4],
        dtype="i4",
    )
    shapes[4:] += 1
    error = ((inks[:, None] - shapes) ** 2).sum((2, 3))
    return shapes, error.argmin(1)


@lru_cache(1)
def tables(rom):
    inks, bank, tile, flip, rgb = library(rom)
    shapes, codes = representatives(inks)
    pages = np.zeros((8, 256), "u1")
    pages[2 * flip + bank // 8, tile] = codes
    base = np.full(256, 255, "u1")
    addr = np.full(256, 255, "u1")
    for i, p in enumerate(RAMPS):
        attrs = bank | p | (flip << 5)
        base[attrs] = i * 8
        addr[attrs] = 0x55 + 2 * flip + bank // 8
    ids = np.zeros((48, 64), "u1")
    attrs = np.zeros_like(ids)
    palettes = np.repeat(RAMPS, 8)
    # Compress the entire child from eight samples to four, with an
    # integer box filter. Search both ramps and all four orientations.
    ref = rgb[palettes[:, None, None], shapes[np.arange(48) % 8]]
    ref = ref.reshape(48, 8, 4, 2, 4).sum(3)
    choices = {}
    for p in RAMPS:
        img = 2 * rgb[p, inks]

        def cost(s):
            v = img[:, :, s].reshape(len(img), -1)
            target = ref.reshape(48, -1)
            return (v * v).sum(1) - 2 * (target @ v.T)

        choices[p] = cost(slice(0, 4)), cost(slice(4, 8))
    for i, a in enumerate(palettes):
        for j, b in enumerate(palettes):
            lowest = 1 << 30
            for p in [6] if 6 in (a, b) else [a, b]:
                left, right = choices[p]
                error = left[i] + right[j]
                if p == 3:
                    error[inks.max((1, 2)) == 3] = 1 << 29
                k = int(error.argmin())
                if error[k] < lowest:
                    lowest = error[k]
                    ids[i, j] = tile[k]
                    attrs[i, j] = bank[k] | p | (flip[k] << 5)
    return {
        0x5500: pages.tobytes(),
        0x5D00: base.tobytes(),
        0x5E00: addr.tobytes(),
        0x6000: ids.tobytes(),
        0x7000: attrs.tobytes(),
    }
