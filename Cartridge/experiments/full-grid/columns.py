"""Map traced cells to the existing span vocabulary, then pack 12-bit columns."""

import numpy as np
from project import OUT, HEIGHTS, DOOR
import dictionary as lib


def unique(a):
    u, inv, count = np.unique(
        np.ascontiguousarray(a).view("V" + str(a.shape[1])).ravel(),
        return_counts=True,
        return_inverse=True,
    )
    return u.view("u1").reshape(-1, a.shape[1]), inv.ravel(), count


def cost(a, b):
    return (
        (lib.GROUP[a] != lib.GROUP[b]) * (lib.PENALTY[a] + lib.PENALTY[b])
        + (a != b) * 2
    ).sum(-1, dtype="i4")


def encode():
    rays = dict(np.load(OUT / "world-rays.npz"))
    src = dict(np.load(OUT / "dense80.npz"))
    painted = dict(np.load(OUT / "densePaint.npz"))
    dense = np.load(OUT / "dense.npz")
    p, _, f, _ = lib.tiles(dense, 80)
    keep, _ = lib.minimize(p, f, 254)
    material = np.vstack((p[keep], np.full((2, 16), DOOR, "u1")))
    p, ii, _, _ = lib.tiles(rays, 80)
    cells = ii.reshape(-1, 14).astype("i4")
    # A surface comparison depends only on its two tile patterns. Reuse
    # these costs for every instance of a vertical strip.
    loss = np.empty((len(p), 256), "u2")
    for i, mat in enumerate(material):
        loss[:, i] = cost(p, mat)
    metrics = []
    encoded = np.zeros((len(cells), 4), "u1")
    lo = 0
    for part, height in enumerate(HEIGHTS):
        book = src["book"][lo : lo + height].T
        before = src["data"].reshape(-1, 4)[:, part]
        after = painted["data"].reshape(-1, 4)[:, part]
        freq = np.bincount(256 * before.astype(int) + after, minlength=65536).reshape(
            256, 256
        )
        lookup = freq.argmax(1)
        visual = material[book[freq.argmax(0)]].reshape(256, -1)
        metrics.append(np.stack([cost(visual, m) for m in visual]))
        for start in range(0, len(cells), 8192):
            sub = cells[start : start + 8192, lo : lo + height]
            total = np.zeros((len(sub), 256), "u2")
            for y in range(height):
                total += loss[sub[:, y, None], book[:, y]]
            total[:, freq.sum(1) == 0] = 65535
            encoded[start : start + len(sub), part] = lookup[total.argmin(1)]
        lo += height
    az = np.arange(64) * 8
    depth = rays["depth"][:, (az[:, None] + [-2, 2]) % 512, 0].reshape(-1, 2)
    cap, foot, lip = [rays[name][:, az, 0].ravel() for name in ("cap", "foot", "lip")]
    clip = np.where(foot == 0, 0, cap + ((foot >= 128) * 128)).astype("u1")
    geom = np.column_stack([depth, clip, lip]).astype("u1")
    packed = src["packed"].T.astype("i4")

    def distances(a, b):
        u, v, c, d = np.abs(a - b).T
        return (
            3 * (u + v)
            + 6 * c
            + d
            + (((a[:, 2] != 0) + (a[:, 2] >> 7)) != ((b[2] != 0) + (b[2] >> 7)))
            * 100000
        )

    u, inv, _ = unique(geom)
    dist = np.stack([distances(u.astype("i4"), z) for z in packed])
    encoded[:, 3] = dist.argmin(0)[inv]
    metrics.append(np.stack([distances(packed, z) for z in packed]))
    poses = {tuple(v): i for i, v in enumerate(dense["poses"])}
    old = painted["data"].reshape(-1, 64, 4)
    for j, pt in enumerate(rays["points"]):
        if tuple(pt) in poses:
            encoded[64 * j : 64 * j + 64] = old[poses[tuple(pt)]]
    # Preserve all unaffected directions when an opening changes state.
    start = len(rays["points"])
    base = rays["changes"][:, 0]
    diff = np.zeros((len(base), 64), bool)
    for key in ("image", "depth", "cap", "foot", "lip"):
        changed = rays[key][start:] != rays[key][base]
        for offset in range(-3, 4):
            diff |= changed[:, (az + offset) % 512].any(axis=2)
    values = encoded.reshape(-1, 64, 4)
    np.copyto(values[start:], values[base], where=~diff[:, :, None])
    print("records", len(encoded), flush=True)
    np.savez(
        OUT / "world-columns.npz", encoded=encoded, metrics=metrics, material=material
    )


def center():
    data = dict(np.load(OUT / "world-columns.npz"))
    u, inv, count = unique(data["encoded"])
    tables = data["metrics"]
    print("distinct", len(u), flush=True)
    # Farthest-first weighted by frequency. Foreground crossings, eye
    # height classes and near wall distances outweigh paint differences.
    weights = count**0.50
    best = np.full(len(u), 2**29, dtype="i4")
    index = np.zeros(len(u), "u2")
    chosen = []
    a, b, c, d = [np.ascontiguousarray(v.astype(np.intp)) for v in u.T]
    for j in range(4096):
        k = np.argmax(best * weights)
        chosen.append(k)
        row = u[k]
        err = (
            tables[0, row[0], a]
            + tables[1, row[1], b]
            + tables[2, row[2], c]
            + tables[3, row[3], d]
        )
        index[err < best] = j
        np.minimum(best, err, out=best)
    selected = u[chosen]
    index = index[inv].reshape(-1, 64)
    assert best.max() < 100000
    print(
        "exact records",
        np.mean(best[inv] == 0),
        "errors",
        np.percentile(best[inv], [50, 95, 100]),
    )
    np.savez(OUT / "world-centers.npz", records=selected, index=index)


if __name__ == "__main__":
    encode()
    center()
