"""A second original material treatment, with stronger in-world light separation."""

import numpy as np
from encode import D, GROUPS, inputs, assign, train, encode, PALETTE
from motion import dictionary, emit
from route import route


def light(image):
    # All colors come from the scene before quantization. Lift the midrange
    # while keeping shadow, seam and doorway values well separated.
    lut = np.interp(
        np.arange(256),
        [0, 10, 20, 35, 56, 80, 120, 182, 247],
        [3, 8, 20, 46, 78, 101, 138, 192, 247],
    )
    out = np.empty_like(image)
    for i in range(0, len(image), 24):
        chunk = image[i : i + 24]
        x = chunk.astype("f")
        lum = x.mean(3)
        gain = lut[lum.astype(int)] / (lum + 0.1)
        base = x * gain[..., None]
        smoothed = base
        for axis in [1, 2]:
            low = np.maximum(0, np.arange(x.shape[axis]) - 1)
            high = np.minimum(x.shape[axis] - 1, low + 2)
            smoothed = (
                smoothed * 2 + smoothed.take(low, axis) + smoothed.take(high, axis)
            ) * 0.25
        # Coherent dark seams and stronger colored liquids relative to walls.
        boost = base + 0.86 * (base - smoothed)
        pool = x[:, :, :, 2] > 1.55 * (x[:, :, :, 1] + 4)
        boost[pool] *= [0.9, 1.26, 1.09]
        green = x[:, :, :, 1] > 1.6 * (x[:, :, :, 0] + 1)
        boost[green] *= [0.87, 1.47, 0.75]
        out[i : i + 24] = np.clip(boost, 0, 248)
    return out


PAINT = PALETTE.copy()
PAINT[:] = [
    [[2, 2, 3], [5, 5, 6], [8, 8, 9], [12, 12, 12]],
    [[4, 4, 5], [11, 11, 11], [16, 16, 16], [26, 26, 25]],
    [[3, 2, 2], [7, 5, 4], [12, 9, 6], [18, 14, 10]],
    [[1, 2, 1], [4, 5, 3], [7, 9, 5], [8, 15, 5]],
    [[1, 2, 6], [3, 5, 14], [8, 8, 9], [18, 13, 8]],
    [[4, 3, 3], [8, 7, 6], [14, 11, 8], [19, 19, 18]],
    [[4, 4, 4], [10, 9, 7], [17, 16, 16], [26, 6, 4]],
    [[2, 3, 4], [5, 6, 8], [9, 10, 11], [18, 21, 22]],
]


def build(large):
    rgb, groups = inputs(GROUPS)
    rgb = light(rgb)
    test, labels = inputs(["audit"])
    test = light(test)
    pal = PAINT[: 8 if large else 5]
    _, z = assign(rgb[::3], pal, 0.15)
    lib = train(z, 456 if large else 240, 12)
    if large:
        # Reserve a small changing set for hard-to-reproduce tile shapes.
        for name, img, keys in [
            ("stream", test, labels),
            ("stream-move", rgb[route()], groups[route()]),
        ]:
            k, z = assign(img, pal, 0.29)
            pack, frames = encode(img, keys, pal, 0.29, lib, True, k, z)
            np.savez(D / (name + ".npz"), **pack)
            np.savez_compressed(D / (name + "-estimate.npz"), frames=frames)
    else:
        bank = dictionary(lib, pal)
        emit(test, labels, lib, pal, bank, "contrast", "audit")
        emit(rgb, groups, lib, pal, bank, "contrast-live", "steady")


if __name__ == "__main__":
    build(False)
    build(True)
