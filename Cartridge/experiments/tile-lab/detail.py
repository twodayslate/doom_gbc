"""Preserve coherent edges and lit detail without lifting black levels globally."""

import numpy as np
from encode import D, GROUPS, inputs, assign, train, encode, PALETTE
from route import route
from motion import dictionary, emit


def trim(image):
    out = np.empty_like(image)
    for i in range(0, len(image), 20):
        src = image[i : i + 20].astype("f")
        temp = src
        for axis in (1, 2):
            pos = np.arange(src.shape[axis])
            temp = 0.25 * (
                2 * temp
                + temp.take(np.maximum(pos - 1, 0), axis)
                + temp.take(np.minimum(pos + 1, len(pos) - 1), axis)
            )
        # A smooth contrast curve preserves the overall exposure of each wall.
        lum = src.mean(-1)
        gain = np.interp(
            lum, [0, 19, 30, 50, 80, 160], [0.9, 0.9, 1.0, 1.10, 1.03, 1.0]
        )
        boost = src * gain[..., None] + 0.75 * (src - temp)
        boost[src[..., 1] > 1.56 * (src[..., 0] + 1)] *= [1.0, 1.5, 0.9]
        out[i : i + 20] = np.clip(boost, 0, 248)
    return out


def build():
    rgb, groups = inputs(GROUPS)
    rgb = trim(rgb)
    test, labels = inputs(["audit"])
    test = trim(test)
    pal = PALETTE.copy()
    pal[2] = [[2, 2, 2], [6, 4, 3], [10, 7, 5], [16, 12, 8]]
    pal[3] = [[1, 2, 1], [3, 4, 2], [6, 7, 4], [6, 12, 4]]
    pal[4] = [[1, 1, 4], [2, 3, 11], [7, 7, 8], [17, 11, 6]]
    pal[6] = [[4, 4, 4], [9, 8, 7], [16, 15, 15], [24, 6, 3]]
    pal[7] = [[2, 2, 3], [4, 5, 7], [8, 9, 11], [15, 17, 18]]
    _, z = assign(rgb[::3], pal, 0.2)
    lib = train(z, 456, 12)
    for name, img, keys in [
        ("detail", test, labels),
        ("detail-move", rgb[route()], groups[route()]),
    ]:
        k, z = assign(img, pal, 0.24)
        pack, frames = encode(img, keys, pal, 0.24, lib, True, k, z)
        np.savez(D / (name + ".npz"), **pack)
        np.savez_compressed(D / (name + "-estimate.npz"), frames=frames)
    pal = pal[:5]
    _, z = assign(rgb[::3], pal, 0.18)
    lib = train(z, 240, 12)
    bank = dictionary(lib, pal)
    emit(test, labels, lib, pal, bank, "trim", "audit")
    emit(rgb, groups, lib, pal, bank, "trim-live", "steady")
    from route import selected

    selected("trim")


if __name__ == "__main__":
    build()
