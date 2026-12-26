"""Fit complete live Relay wall strips to one cartridge bank.

Each of 8 materials owns a subset of the 256 representatives. The input
is generated from the procedural material and the linked tile atlas. No
camera, map, gameplay history or reference screenshots enter the fit.
"""

import numpy as np
from compile_relay import PAGE
from encode import variants
from native import pixels
from shared import NATIVE_COLORS, SLOTS


def _palette_tiles(strips, rom):
    """Decode each unique source tile and attribute using its CGB flips."""
    atlas = 498 * PAGE
    tiles = variants(pixels(np.frombuffer(rom, "u1", 3840, atlas)))
    raw = np.frombuffer(rom, "<u2", 20, atlas + 3840).reshape(5, 4)
    palette = np.zeros((8, 4, 3), "u1")
    palette[NATIVE_COLORS] = (raw[:, :, None] >> [0, 5, 10]) & 31
    slots = np.full((2, 256), -1, "i4")
    bank, ids = np.array(SLOTS).T
    slots[bank >> 3, ids] = np.arange(len(ids))
    pairs, index = np.unique(strips[:, :28].reshape(-1, 2), axis=0, return_inverse=True)
    tile, attr = pairs.astype("i4").T
    shape = slots[(attr & 8) >> 3, tile]
    assert shape.min() >= 0 and np.isin(attr & 7, NATIVE_COLORS).all()
    ink = tiles[shape + 240 * ((attr & 96) >> 5)]
    return palette[(attr & 7)[:, None], ink], index.reshape(8, 512, 14)


def _distances(rgb, index):
    # A dot product between 8x8 RGB555 tiles fits exactly in binary32.
    # Add the 14 rows using integer arithmetic for deterministic ties.
    flat = rgb.reshape(len(rgb), -1).astype("f")
    gram = (flat @ flat.T).astype("i4")
    norm = gram.diagonal()
    error = norm[:, None] + norm[None, :] - 2 * gram
    distance = np.zeros((8, 512, 512), "i4")
    for row in index.transpose(2, 0, 1):
        distance += error[row[:, :, None], row[:, None, :]]
    return distance


def _representatives(distance):
    """Select real strips, keeping their palette boundaries and fine seams."""
    # Start with one representative per material. Allocate additional
    # slots to the material with most residual error per slot so far.
    chosen = [[i] for i in distance.sum(1, dtype="i8").argmin(1)]
    residual = np.stack([d[c[0]] for d, c in zip(distance, chosen, strict=True)])
    for _ in range(256 - len(chosen)):
        material = (
            residual.sum(1, dtype="i8") / np.array(list(map(len, chosen)))
        ).argmax()
        errors = distance[material]
        prev = residual[material]
        improvement = np.minimum(errors, prev).sum(1, dtype="i8")
        i = improvement.argmin()
        chosen[material].append(i)
        np.minimum(prev, errors[i], out=prev)

    # Refine each cluster by choosing its member with least total error.
    # Group source entries by material, axis, log distance, then phase.
    selectors = np.empty((8, 512), "u1")
    indices = []
    for m, (errors, centers) in enumerate(zip(distance, chosen, strict=True)):
        for _ in range(10):
            codes = errors[centers].argmin(0)
            updated = []
            for j in range(len(centers)):
                members = np.flatnonzero(codes == j)
                cost = errors[np.ix_(members, members)].sum(0, dtype="i8")
                updated.append(members[cost.argmin()])
            if updated == centers:
                break
            centers = updated
        selectors[m] = errors[centers].argmin(0) + len(indices)
        indices.extend(512 * m + np.asarray(centers))
    assert len(indices) == 256 and np.unique(selectors).size == 256
    return selectors, np.asarray(indices)


def fit(layers, rom):
    """Return 4096 byte selectors and 256 padded, 32-byte strips."""
    assert len(layers) == 17 and all(len(layer) == 0x2200 for layer in layers[:16])
    strips = np.frombuffer(
        b"".join(layer[512:] for layer in layers[:16]), "u1"
    ).reshape(4096, 32)
    assert not strips[:, 28:].any()
    rgb, index = _palette_tiles(strips, rom)
    selectors, indices = _representatives(_distances(rgb, index))
    selected = indices[selectors]
    assert (selected // 512 == np.arange(8)[:, None]).all()
    return selectors.tobytes(), strips[indices].tobytes()


def check():
    """Compare selector reconstruction to uncompressed strips, outside gameplay."""
    from hashlib import sha256
    from compile_relay import BASE, generate

    rom = BASE.read_bytes()
    layers = generate(rom)
    selectors, library = fit(layers, rom)
    assert (selectors, library) == fit(layers, rom)
    source = np.frombuffer(
        b"".join(layer[512:] for layer in layers[:16]), "u1"
    ).reshape(4096, 32)
    restored = np.frombuffer(library, "u1").reshape(256, 32)[
        np.frombuffer(selectors, "u1")
    ]
    rgb, before = _palette_tiles(source, rom)
    colors, after = _palette_tiles(restored, rom)
    delta = np.abs(rgb[before].astype("i2") - colors[after]).max(-1)
    assert len(selectors) == 4096 and len(library) == 8192
    assert delta.size == 4096 * 14 * 64
    print(
        "Neutral strip pixels",
        delta.size,
        "within two",
        int((delta <= 2).sum()),
        "exact",
        int((delta == 0).sum()),
    )
    print("Selector and strip SHA256", sha256(selectors + library).hexdigest())


if __name__ == "__main__":
    check()
