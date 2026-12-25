"""Orthogonal symmetry and periodic translation replace per-camera floor tiles."""

import json
import math

import numpy as np
import overlay
from art import artwork, classify, names, surfaces, train
from compile_views import archive, build
from scene import D, load


def layer():
    x = np.arange(160) + 0.5 - 80
    z = 41 * 80 / (np.arange(80, 112) + 0.5 - 56)
    dx = x[None, :] * z[:, None] / 80
    size = overlay.SIZE
    out = []
    for a in range(33 + overlay.PERIOD):
        if a < 33:
            th = a * math.pi / 128
            c, s = math.cos(th), math.sin(th)
            u = z[:, None] * c - dx * s
            v = z[:, None] * s + dx * c
        else:
            u = dx
            v = (1408 + a - 33 - 1616) - z[:, None]
        t = ((np.floor(u / size + 0.5) + np.floor(v / size + 0.5)) % 2).astype(bool)
        out.append(t.reshape(4, 8, 20, 8).transpose(0, 2, 1, 3))
    return np.asarray(out).reshape(-1, 8, 8)


def projected(tiles, masks):
    pick = classify(tiles)
    codes = []
    for sample in masks:
        idx, flags, _ = pick(sample)
        codes.append((idx - 96) | flags)
    return bytes(codes)


def decorate():
    masks = layer()
    ground = {}
    original = {}
    for name in names:
        k, h, vs, bb = load(name)
        ground[name] = surfaces(name, k, bb)
        original[name] = vs
    # Twelve stipple patterns, six full-contrast liquid edge patterns.
    floor = train([(masks, 1)], count=10)
    floor[0] = (110, floor[0][1])
    floor[1] = (111, floor[1][1])
    floor[2:] = [(i + 112, t) for i, (_, t) in enumerate(floor[2:])]
    liquid = train([(g[1][-1], 1) for g in ground.values()], count=6)
    liquid[2:] = [(i + 122, t) for i, (_, t) in enumerate(liquid[2:])]
    pick = classify(liquid)
    stream = projected(floor, masks)
    atlas = np.frombuffer(stream, np.uint8).reshape(-1, 4, 20)
    tiles = liquid[:2] + floor + liquid[2:]
    expected = {}
    encoded = {}
    for name, original_views in original.items():
        frames = [[bytearray(c) for c in f] for f in original_views]
        gray, shore = ground[name]
        for i, x, y, mask in zip(*shore):
            c = frames[i][x]
            tile, flag, error = pick(mask)
            if tile in (16, 48) or error > 10:
                continue
            c[y] = tile
            c[y + 14] = 8 | flag
        result = [[bytearray(c) for c in row] for row in frames]
        for i, x, y, _ in zip(*gray):
            c = frames[i][x]
            if c[y + 14] != 13 or c[y] not in (16, 17, 109):
                continue
            q = i % 64
            if name == "walk":
                k = 33 + i % overlay.PERIOD
                flip = False
            else:
                k = min(q, 64 - q)
                flip = q > 32
            idx = int(atlas[k, y - 10, 19 - x if flip else x])
            assert c[y] != 255
            c[y] = 255
            d = result[i][x]
            d[y] = idx | 96
            d[y + 14] = 13 | ((idx & 96) ^ (32 if flip else 0))
        encoded[name] = [list(map(bytes, f)) for f in frames]
        expected[name] = [list(map(bytes, f)) for f in result]
        assert all(
            c[28:] == d[28:] for a, b in zip(expected[name], original_views) for c, d in zip(a, b)
        )
        print(name, len(archive(encoded[name], 0)[0]), flush=True)
    # The entry panorama and walk overlap at y=1616, facing north.
    assert expected["entry"][192] == expected["walk"][208]
    (D / "atlas.expected.json").write_text(
        json.dumps({n: [[c.hex() for c in f] for f in ff] for n, ff in expected.items()})
    )
    build("atlas", encoded, artwork(tiles, soft=True), stream)


if __name__ == "__main__":
    decorate()
