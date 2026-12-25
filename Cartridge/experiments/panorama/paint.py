"""Match finite projected surface profiles to a small shared tile dictionary."""

import re
import numpy as np
from geometry import (
    ACID,
    CEIL,
    COPPER,
    DARK,
    DOOR,
    FLOOR,
    LAMP,
    OUT,
    OVER,
    POST,
    ROOT,
    SIDE,
    STEEL,
    STEP,
    WATER,
    SHADOW_POST,
)


def colors():
    # Native Fast Play shape numbers 110..127 are the only empty slots.
    # The low and high planes of a row are stored consecutively.
    patterns = [
        "11111111 22222222 11111111 11111111 11111111 11111111 11111111 11111111",
        "00000000 33333333 22222222 22222222 22222222 22222222 11111111 00000000",
        "11111111 00000000 33333333 33333333 33333333 22222222 00000000 11111111",
        "22222221 22222221 22222221 22222221 22222221 11111110 00000000 11111111",
        "00000000 33333332 22222221 22222221 22222221 22222221 22222221 22222221",
        "00000000 11111111 11222211 11111111 11222211 11111111 11222211 00000000",
        "33333332 22222221 22111121 22222221 22222221 22222221 33333332 11111110",
        "01111110 02333320 02111120 02111120 02111120 02111120 02222220 00000000",
        "11222211 11111111 11111111 11111111 11111111 11111111 11112211 11111111",
        "11111111 11111111 11111111 11111111 11111111 11111111 00000000 22222222",
        "01122331 01122331 01122331 01122331 01122331 01122331 01122331 01122331",
        "02222221 02333321 02222221 02222221 02222221 02222221 01111111 00000000",
        "11111111 11111111 00000000 22222222 22222222 22222222 22222222 11111111",
        "11111111 11111111 11111111 11111111 11111111 11111111 00000000 22222222",
        "11111111 11111111 11111111 11111111 11111111 11111111 11111111 00000000",
        "11111111 11111111 11111111 01111111 00111111 00011111 00001111 00000111",
        "22222222 11111111 11111111 11111111 11111111 11111111 11111111 00000000",
        "22222222 22222222 11111111 11111111 11111111 11111111 00000000 11111111",
    ]
    return bytes(
        sum(((int(v) >> plane) & 1) << (7 - i) for i, v in enumerate(row))
        for p in patterns
        for row in p.split()
        for plane in (0, 1)
    )


def install(img):
    text = (ROOT / "plugins/phobos/engine/include/fast_color_data.inc").read_text()
    shapes = bytes(map(int, re.findall(r"\d+", text.split("fast_shapes[]={")[1].split("}")[0])))
    assert img.count(shapes) == 1 and shapes[94 * 16 :] == bytes(18 * 16)
    p = img.index(shapes) + 94 * 16
    img[p : p + 288] = colors()


def ink(top, bottom, row, first, last):
    # Palette and signed GBC pattern. Reserve the brightest shades for
    # metal corners, recessed lights, and the raised edges of the basin.
    t = top if top == bottom or bottom in (CEIL, FLOOR, WATER) else bottom
    if top != bottom:
        if top == CEIL:
            return (4 if bottom != OVER else 2, 10 if bottom in (POST, STEEL, LAMP) else 9)
        if bottom == FLOOR:
            return (
                30 if top != WATER else 14,
                10 if top in (POST, STEEL, LAMP) else 11 if top == WATER else 9,
            )
        if bottom == WATER:
            return (111 if top == STEP else 30, 11)
    if t == CEIL:
        return (16 if row != 2 else 110, 13)
    if t == FLOOR:
        return (119 if row == 12 else 17 if row == 10 else 16, 13)
    if t == WATER:
        return (118 if row % 3 == 1 else 16, 11)
    if t == ACID:
        return (85, 8)
    if t == DARK:
        return (0, 13)
    if t == STEP:
        return (111, 9)
    if t == OVER:
        return (115, 13)
    if t == LAMP:
        return (120, 10)
    if t == DOOR:
        return (89 if row == 6 else 88, 10)
    if t == POST:
        return (75 if first else 76 if last else 65, 10)
    if t == STEEL:
        return (121, 10)
    if first and last:
        return (116, 9)
    if first:
        return (114, 9)
    if last:
        return (113, 9)
    if row == 6:
        return (115, 9)
    return (116 if t == COPPER else 117, 9)


def train(buf, ft, lp, ld, painter=None):
    # Retain representative profiles by frequency and weighted distance to
    # existing profiles. Rare pillar and water transitions get extra weight.
    p, idx, counts = np.unique(buf, axis=0, return_inverse=True, return_counts=True)
    idx = idx.ravel()
    n = len(p)
    closest = np.full(n, 10000, dtype=np.int32)
    assign = np.zeros(n, np.int32)
    importance = np.array([1, 1, 3, 2, 5, 2, 4, 2, 3, 2, 2, 4, 1, 1])[p]
    if painter:
        importance[p == SHADOW_POST] = 5
    weight = np.sqrt(counts)
    chosen = []
    for j in range(256):
        k = np.argmax(closest * weight)
        chosen.append(k)
        diff = ((p != p[k]) * (importance + importance[k])).sum(1)
        assign[diff < closest] = j
        np.minimum(closest, diff, out=closest)
    ids = assign[idx]
    print(
        "Matching",
        n,
        "profiles, exact %.2f%%, mean band disagreement %.2f%%"
        % (100 * np.mean(closest[idx] == 0), 100 * np.mean(buf != p[np.array(chosen)[ids]])),
        flush=True,
    )
    profiles = []
    pairs = {}
    for j, k in enumerate(chosen):
        raw = p[k].reshape(14, 2)
        visible = [
            i
            for i, (a, b) in enumerate(raw)
            if a in (COPPER, SIDE, POST) or b in (COPPER, SIDE, POST)
        ]
        record = []
        for y, (a, b) in enumerate(raw):
            tile = (
                painter(raw, y)
                if painter
                else ink(a, b, y, visible and y == visible[0], visible and y == visible[-1])
            )
            record.append(pairs.setdefault(tile, len(pairs)))
        mask = ids == j
        # A lip is stored only where the majority of originals have one.
        ok = mask & (ft != 0)
        if ok.sum() * 2 > mask.sum():
            floor = 128 if (ft[ok] >= 128).mean() >= 0.5 else 0
            record.extend([floor + int(np.median(lp[ok])), int(np.median(ld[ok]))])
        else:
            record.extend([0, 0])
        profiles.extend(record)
    tables = b"".join(bytes(k[i] for k in pairs).ljust(256, b"\x00") for i in (0, 1))
    return p[np.array(chosen)], bytes(profiles), tables, ids.astype("u1")


def match(profiles, buf):
    p, idx = np.unique(buf, axis=0, return_inverse=True)
    importance = np.array([1, 1, 3, 2, 5, 2, 4, 2, 3, 2, 2, 4, 1, 1])
    dist = np.stack([((p != k) * (importance[p] + importance[k])).sum(1) for k in profiles])
    return np.argmin(dist, axis=0)[idx.ravel()].astype(np.uint8)


def streams(ids, depth):
    return np.stack((ids, np.rint(depth / 4).clip(1, 255).astype("u1")), axis=1).reshape(-1, 128)


if __name__ == "__main__":
    z = np.load(OUT / "traces.npz")
    profiles, patterns, table, codes = train(z["buf"], z["ft"], z["lp"], z["ld"])
    np.savez(
        OUT / "ring.npz",
        raw=streams(codes, z["z"]),
        ids=z["ids"],
        profiles=profiles,
        patterns=np.frombuffer(patterns, "u1"),
        table=np.frombuffer(table, "u1"),
    )
