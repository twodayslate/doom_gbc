"""Extend the panorama grid while retaining the existing dictionaries and collision data."""

import numpy as np
import dictionary as lib
from project import OUT, REGIONS, DENSE, trace, HEIGHTS, DOOR
from scene import m

# Continuous strips across the corridor, and out past the crossing boundary.
EXTENDED = [
    *REGIONS,
    ("bend", 2064, 496, 6, 5),
    ("hall", 2096, 576, 2, 44),
    ("ledge", 3920, 1280, 4, 8),
]


def cells(regions):
    for _, x, y, w, h in regions:
        assert w % 2 == 0
        for r in range(h):
            for c in range(w):
                u, v = x // 16 + c, y // 16 + r
                yield (
                    [
                        (16 * u + dx, 16 * v + dy, int(m.grid[v, u]))
                        for dy in (4, 12)
                        for dx in (4, 12)
                    ]
                    if m.open[v, u]
                    else []
                )


def bake():
    assert DENSE
    old = set(map(tuple, np.load(OUT / "dense.npz")["poses"]))
    pos = [p for c in cells(EXTENDED) for p in c if p not in old]
    assert len(pos) == len(set(pos))
    result = [trace(pos[i : i + 12]) for i in range(0, len(pos), 12)]
    np.savez(
        OUT / "more.npz",
        poses=pos,
        **{
            k: np.concatenate(a)
            for k, a in zip(("image", "depth", "cap", "foot", "lip"), zip(*result))
        },
    )
    print("additional poses", len(pos))


def extend(used, data):
    """Nearest existing span and depth codes, using the original distance functions."""
    extra = dict(np.load(OUT / "more.npz"))
    source = dict(np.load(OUT / "dense80.npz"))
    book = source["book"]
    material = np.vstack((used, np.full((2, 16), DOOR, "u1")))
    center = np.arange(64) * 8
    depth = extra["depth"][:, (center[:, None] + [-2, 2]) % 512, 0].reshape(-1, 2)
    cap, foot, lip = [
        extra[name][:, center, 0].ravel() for name in ("cap", "foot", "lip")
    ]
    clip = np.where(foot == 0, 0, cap + ((foot >= 128) * 128)).astype("u1")
    geometry = np.column_stack([depth, clip, lip]).astype("i4")
    group = (clip != 0) + (clip >> 7)
    best = np.full(len(clip), 10**7)
    out = np.empty((len(best), 4), "u1")
    for j, row in enumerate(source["packed"].T):
        a, b, c, d = np.abs(geometry - row).T
        err = (
            3 * (a + b)
            + 6 * c
            + d
            + (group != (int(row[2] != 0) + int(row[2] >> 7))) * 100000
        )
        out[err < best, 3] = j
        np.minimum(best, err, out=best)
    p, ii, _, _ = lib.tiles(extra, 80)
    tiles = p[ii].reshape(-1, 14, 16)
    start = 0
    for part, h in enumerate(HEIGHTS):
        shapes = tiles[:, start : start + h].copy().reshape(len(best), -1)
        raw, inv = np.unique(shapes, axis=0, return_inverse=True)
        grp, weight = lib.GROUP[raw], lib.PENALTY[raw]
        best_cost = np.full(len(raw), 10**7)
        nearest = np.zeros(len(raw), "u1")
        before = source["data"].reshape(-1, 4)[:, part]
        after = data.reshape(-1, 4)[:, part]
        for j, row in enumerate(book[start : start + h].T):
            labels = after[before == j]
            if not len(labels):
                continue
            pat = material[row].ravel()
            cost = (
                (grp != lib.GROUP[pat]) * (weight + lib.PENALTY[pat]) + (raw != pat) * 2
            ).sum(1)
            nearest[cost < best_cost] = np.bincount(labels).argmax()
            np.minimum(cost, best_cost, out=best_cost)
        out[:, part] = nearest[inv.ravel()]
        start += h
    np.savez(OUT / "additional.npz", data=out, tiles=tiles, poses=extra["poses"])
    print(
        "expanded dictionary",
        len(np.unique(np.vstack([data.reshape(-1, 4), out]), axis=0)),
    )


if __name__ == "__main__":
    bake()
    p, _, f, _ = lib.tiles(np.load(OUT / "dense.npz"), 80)
    used, _ = lib.minimize(p, f, 254)
    extend(p[used], np.load(OUT / "densePaint.npz")["data"])
