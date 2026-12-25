"""Train one shared set of 8x8 silhouettes for near ground and liquid edges."""

import json
import math
import re
from collections import Counter

import numpy as np
from compile_views import archive, build
from scene import ROOT, D, load, raw

names = ["entry", "computer", "walk", "zigzag", "stairs", "door", "pool", "east"]


def surfaces(name, key, bb):
    b = np.frombuffer(b"".join(bb), np.uint8).reshape(-1, 20, 14, 2)
    # Only full floor cells. Keep transitions, stairs, doors and drops intact.
    gray = ((b == 0) | (b == 2)).all(axis=-1)
    gray[:, :, :10] = False
    a, x, y = np.nonzero(gray)
    px = np.arange(8) + 0.5
    side = (x[:, None, None] * 8 + px[None, None, :] - 80) / 80
    forward = 41 * 80 / (y[:, None, None] * 8 + px[None, :, None] - 56)
    walk = name == "walk"
    theta = np.broadcast_to(192 if walk else a, a.shape)[:, None, None] * (math.pi / 128)
    cs = np.cos(theta)
    sn = np.sin(theta)
    wx = key[0] + forward * (cs - sn * side)
    wy = key[1] + (a[:, None, None] if walk else 0) + forward * (sn + cs * side)
    floor = ((np.floor(wx / 64) + np.floor(wy / 64)) % 2).astype(bool)
    # Locate a material boundary per horizontal scan instead of stretching a
    # horizontal half tile over the full 8px. Exclude ledges and wall caps.
    f = b.reshape(-1, 20, 28)
    left = (f[:, :-1, :] == 10) & (f[:, 1:, :] == 9)
    right = (f[:, :-1, :] == 9) & (f[:, 1:, :] == 10)
    good = ((b == 9) | (b == 10)).all(axis=-1)
    near = np.zeros_like(f, bool)
    near[:, :-1, :] |= left | right
    near[:, 1:, :] |= left | right
    good &= near.reshape(b.shape).any(axis=-1)
    good[:, :, :9] = False
    ia, ix, iy = np.nonzero(good)
    # Estimate the edge from adjacent 4px samples, including steep lines.
    field = np.pad(f, ((0, 0), (2, 2), (2, 2)), mode="edge")
    t = np.arange(-2, 3)
    block = field[
        ia[:, None, None],
        ix[:, None, None] + 2 + t,
        iy[:, None, None] * 2 + 2 + np.arange(-2, 4)[:, None],
    ]
    u = np.where(block == 10, 1.0, np.where(block == 9, -1.0, 0.0))

    # Smooth the local signed material mask with a separable tent filter.
    def weights(x, d):
        return np.maximum(1 - abs(x[:, None] - d) / 11, 0)

    mask = (weights(px, np.arange(-6, 18, 4)) @ u @ weights(px, t * 8 + 4).T) > 0
    return [(a, x, y, floor), (ia, ix, iy, mask)]


def variants(tile):
    for flags in [0, 32, 64, 96]:
        yield flags, tile[:: (-1 if flags & 64 else 1), :: (-1 if flags & 32 else 1)]


def pack(tile):
    return sum(int(p) << i for i, p in enumerate(tile.flat))


def train(arrays, count=18):
    # Group by 4x4 occupancy, then derive the 8x8 majority silhouettes.
    buckets = Counter()
    nums = {}
    for samples, w in arrays:
        masks, c = np.unique(
            np.packbits(samples.reshape(-1, 64), axis=1).view(np.uint64), return_counts=True
        )
        for sample, frequency in zip(masks, c):
            mask = np.unpackbits(np.frombuffer(sample.tobytes(), np.uint8)).reshape(8, 8)
            code = pack(mask.reshape(4, 2, 4, 2).sum(axis=(1, 3)) >= 2)
            buckets[code] += frequency * w
            nums[code] = nums.get(code, 0) + mask.astype(float) * frequency * w
    tiles = [(16, np.zeros((8, 8), bool)), (48, np.ones((8, 8), bool))]
    mean = [nums[k] * 2 >= v for k, v in buckets.items()]
    codes = [pack(u) for u in mean]
    weights = list(buckets.values())
    for i in range(count):
        d = [pack(t) for _, tile in tiles for _, t in variants(tile)]
        val = [min((a ^ b).bit_count() for b in d) for a in codes]
        j = max(range(len(val)), key=lambda j: val[j] * weights[j])
        tiles.append((110 + i, mean[j]))
    return tiles


def classify(tiles):
    variants_by_id = {}
    for idx, tile in tiles:
        for flags, t in variants(tile):
            variants_by_id.setdefault(pack(t), (idx, flags))

    def pick(sample):
        k = pack(sample)
        if k not in memo:
            z = min(variants_by_id, key=lambda z: (k ^ z).bit_count())
            memo[k] = (*variants_by_id[z], (k ^ z).bit_count())
        return memo[k]

    memo = {}
    return pick


def artwork(tiles, soft=False):
    text = (ROOT / "plugins/phobos/engine/include/fast_color_data.inc").read_text()
    shapes = bytes(map(int, re.findall(r"\d+", text.split("fast_shapes[]={")[1].split("}")[0])))
    assert raw.count(shapes) == 1 and len(shapes) == 1792 and shapes[94 * 16 :] == bytes(18 * 16)
    p = raw.index(shapes) + 94 * 16

    def paint(img):
        for idx, mask in tiles[2:]:
            loc = p + (idx - 110) * 16
            pix = 1 + mask.astype(int)
            if soft and idx < 122:
                x, y = np.indices((8, 8))
                stipple = (np.minimum(x, 7 - x) + 2 * np.minimum(y, 7 - y)) % 4 == 0
                pix = 1 + (mask & stipple).astype(int)
            img[loc : loc + 16] = bytes(
                sum(((v >> bit) & 1) << (7 - x) for x, v in enumerate(row))
                for row in pix
                for bit in [0, 1]
            )

    return paint


def prepare():
    ground = {}
    views = {}
    for name in names:
        k, h, vs, b = load(name)
        ground[name] = surfaces(name, k, b)
        views[name] = vs
    tiles = train([(a[-1], w) for g in ground.values() for a, w in zip(g, (1, 6))])
    pick = classify(tiles)
    for name in names:
        vs = [[bytearray(c) for c in f] for f in views[name]]
        counts = Counter()
        for (a, x, y, arr), palette in zip(ground[name], (13, 8)):
            for i, u, v, mask in zip(a, x, y, arr):
                c = vs[i][u]
                if palette == 13 and (c[v + 14] != 13 or c[v] not in (16, 17, 109)):
                    continue
                idx, flags, _ = pick(mask)
                if palette == 8 and idx in (16, 48):
                    continue
                c[v] = idx
                c[v + 14] = palette | flags
                counts[palette] += 1
        views[name] = [list(map(bytes, f)) for f in vs]
        print(name, dict(counts), len(archive(views[name], 0)[0]), flush=True)
    return views, tiles


def bake_art(tag, views, tiles):
    for name, frames in views.items():
        old = load(name)[2]
        assert len(frames) == len(old)
        assert all(c[28:] == d[28:] for a, b in zip(frames, old) for c, d in zip(a, b))
    (D / (tag + ".expected.json")).write_text(
        json.dumps({n: [[c.hex() for c in frame] for frame in ff] for n, ff in views.items()})
    )
    build(tag, views, artwork(tiles))


if __name__ == "__main__":
    views, tiles = prepare()
    bake_art("pilot", dict(list(views.items())[:4]), tiles)
