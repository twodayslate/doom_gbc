"""Generate geometry-only 1024-bearing inputs for a single-camera renderer test.

Inputs are the engine world, its material dictionary, and camera coordinates.
The compiler never reads comparison pixels or builds per-room art.
"""

from pathlib import Path
import csv
import numpy as np
from project import OUT, m, trace

D = Path("build/column-width/dense")


def vocabulary(src):
    # Train once from existing engine geometry and the existing atlas.
    # For each vertical material sequence learn the most common tile in
    # that row. Rare unseen tuples use the closest material sequence.
    image = np.load(OUT / "world-rays.npz")["image"][:, ::8].copy().reshape(-1, 14, 4)
    record = src["records"][src["index"].ravel()]
    lut = []
    for row, slot in enumerate([0] * 5 + [1] * 4 + [2] * 5):
        cell = src["book"][row, record[:, slot]]
        key = image[:, row].astype("i4") @ [4096, 256, 16, 1]
        seen, ix = np.unique(key, return_inverse=True)
        counts = np.bincount(ix * 256 + cell, minlength=len(seen) * 256).reshape(
            -1, 256
        )
        lut.append((seen, counts.argmax(1)))
    return lut


def encode(tiles, raw, packed):
    original, z, cap, foot, lip = raw
    image = original.reshape(-1, 14, 4)
    body = []
    for row, (known, ids) in enumerate(tiles):
        keys, inverse = np.unique(
            image[:, row].astype("i4") @ [4096, 256, 16, 1], return_inverse=True
        )

        def split(v):
            return (v[:, None] >> [12, 8, 4, 0]) & 15

        closest = (split(keys)[:, None] != split(known)).sum(2).argmin(1)
        body.append(ids[closest][inverse])
    signatures = np.stack(body, 1).astype("u1")
    # Match distance and clip to the original 256 geometry entries.
    clip = np.where(foot == 0, 0, cap + ((foot >= 128) * 128))
    values = np.stack([z, z, clip, lip], axis=-1).reshape(-1, 4)
    g, index = np.unique(values, axis=0, return_inverse=True)
    candidates = packed.T.astype("i4")
    delta = np.abs(g[:, None] - candidates)
    cost = (delta * [3, 3, 6, 1]).sum(2)
    cost += 100000 * ((g[:, 2:3] != 0) != (candidates[:, 2] != 0))
    cost += 100000 * ((g[:, 2:3] >> 7) != (candidates[:, 2] >> 7))
    geo = cost.argmin(1)[index.ravel()].astype("u1")
    return signatures.reshape(-1, 1024, 14), geo.reshape(-1, 1024)


def prepare():
    D.mkdir(exist_ok=True, parents=True)
    with (D.parent / "scores.csv").open() as f:
        cases = [
            r
            for r in csv.DictReader(f)
            if r["columns"] == "20" and r["grid"] == "pc-4x4"
        ]
    coords = [
        (
            int(r["x"]) - m.ox,
            m.oy - int(r["y"]),
            int(r["sector"]),
            int(r["name"] == "door-open"),
        )
        for r in cases
    ]
    # Four additional stationary timing controls use normal combat harness starts.
    coords.extend(
        (x, y, int(m.grid[y // 16, x // 16]), 0)
        for x, y in [(1856, 1616), (1205, 1232), (2956, 392), (3824, 1278)]
    )
    coords = sorted(set(coords))
    high = []
    for x, y, sector, door in coords:
        levels = list(m.sectors)
        if door:
            assert m.native[4][2] * 8 == 88
            levels[4] = (levels[4][0], 88, *levels[4][2:])
        high.append(trace([(x, y, sector)], sectors=levels, bearings=1024))
    sigs, geo = encode(
        vocabulary(dict(np.load(OUT / "Glide.npz"))),
        [np.concatenate(part) for part in zip(*high)],
        np.load(OUT / "Glide.npz")["packed"],
    )
    tables = []
    indices = []
    counts = []
    for sig in sigs:
        keys, ix = np.unique(sig, axis=0, return_inverse=True)
        assert len(keys) <= 256, len(keys)
        book = np.zeros((14, 256), "u1")
        book[:, : len(keys)] = keys.T
        tables.append(book)
        indices.append(ix.ravel().astype("u1"))
        counts.append(len(keys))
    print(
        "positions",
        len(coords),
        "unique 14-tile profiles",
        min(counts),
        max(counts),
        flush=True,
    )
    np.savez_compressed(
        D / "inputs.npz", coords=coords, book=tables, indices=indices, geo=geo
    )


if __name__ == "__main__":
    prepare()
