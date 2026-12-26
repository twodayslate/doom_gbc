"""Fit a one-pixel sloping contour at mixed tile boundaries using resident primitives."""

from build import build
import numpy as np
from project import OUT, FLOOR, CEIL, PATH, TOXIC, POOL
import dictionary as lib
from finishes import finish


def contours(src):
    # Recover the distribution of source samples for every shared span.
    # Reserve the unused virtual material slots for frequent slopes.
    rays = np.load(OUT / "world-rays.npz")
    p, ii, f, _ = lib.tiles(rays, 80)
    col = src["records"][src["index"].ravel()]
    ids = ii.reshape(-1, 14)
    mixed = np.flatnonzero(p.min(1) != p.max(1))
    mats = p[mixed].reshape(-1, 4, 4)
    mats = mats.repeat(2, axis=1).repeat(2, axis=2)
    patterns, nums, banks = lib.resident()
    valid = (nums >= 160) & (banks == 0) & ((nums % 32) >= 8)
    slopes = patterns[valid]
    flags = np.repeat([0, 32, 64, 96], len(slopes))
    shapes = np.concatenate(
        [slopes, slopes[:, :, ::-1], slopes[:, ::-1], slopes[:, ::-1, ::-1]]
    )
    index = np.tile(nums[valid], 4)
    rows = []
    book = src["book"]
    for y in range(14):
        part = int(y >= 5) + int(y >= 9)
        rows.append(col[:, part].astype(int) + y * 256)
    keys = np.column_stack(rows)
    count = np.bincount(keys.ravel(), minlength=3584)
    suggestions = []
    for target, palette, kind in [
        ((FLOOR, CEIL), 5, 0),
        ((POOL,), 3, 1),
        ((PATH,), 1, 0),
    ]:
        mark = np.isin(mats, target)
        # Avoid turning narrow vertical posts or door jambs into triangles.
        take = (mark[:, 0].sum(1) != mark[:, -1].sum(1)) & (
            mark[:, :, 0].sum(1) != mark[:, :, -1].sum(1)
        )
        if kind:
            take &= (mats != TOXIC).all((1, 2))
        keys1 = np.zeros(len(p), bool)
        keys1[mixed[take]] = True
        chosen = keys1[ids]
        mask = np.isin(p[ids[chosen]], target)
        group = keys[chosen]
        bins = np.bincount(group, minlength=3584)
        votes = np.stack(
            [np.bincount(group, weights=part, minlength=3584) for part in mask.T],
            axis=1,
        )
        for k in np.flatnonzero((bins >= 4) & (bins >= count * 0.4)):
            y, span = divmod(int(k), 256)
            code = book[y, span]
            if code in (55, 56, 57, 58, 255, 136, 156, 164, 176):
                continue
            goal = (votes[k] / bins[k]).reshape(4, 4).repeat(2, 0).repeat(2, 1)
            # Pool uses the low ink on the wet side. On the stone and
            # bronze palettes the plane is the lighter side.
            if kind:
                goal = 2 - goal
            error = ((shapes - goal) ** 2).sum((1, 2))
            j = error.argmin()
            if error[j] > 10:
                continue
            suggestions.append(
                (int(bins[k]), y, span, (index[j], int(flags[j]) + palette))
            )
    used = {}
    for _, y, span, key in sorted(suggestions, reverse=True):
        if key not in used:
            if len(used) >= 38:
                continue
            used[key] = 90 + len(used)
            src["nums"][used[key]], src["attrs"][used[key]] = key
        book[y, span] = used[key]
    print(len(suggestions), "candidate slopes", len(used), "extra shapes")
    return book


def soft(src):
    finish(src)
    book = contours(src)
    # Continuous horizontal tread across adjacent fragments of the same
    # projected riser. Leave partial pool curbs and deck edges independent.
    book[np.isin(book, [55, 56, 57, 58])] = 58
    src["atlas"] = src["atlas"].copy()
    tile = src["atlas"].reshape(18, 16)

    def art(k, pattern):
        tile[k - 110] = np.frombuffer(lib.encode(lib.pattern(*pattern.split())), "u1")

    art(110, "11111111 11111111 11111111 11111111 11111111 11111111 11111111 11111111")
    art(116, "00000000 11111111 11111111 11111111 11111111 11111111 11111111 11111111")
    art(118, "01111110 12222221 11111111 11111111 11111111 11111111 01111110 00000000")
    art(119, "11111111 11111111 11111111 11111111 11111111 11111111 11111111 11111111")
    art(121, "00000000 00000000 01000000 00011000 00000000 00000000 00000000 00000000")
    art(122, "00000000 00000000 00000000 00000000 00000000 00000000 00000000 00000000")
    art(124, "11111111 11111111 11111111 01110011 11111111 11111111 11111111 00000000")
    art(125, "11111111 11111111 11011111 11111111 11111111 11111111 11111111 11111111")
    art(127, "11111111 11111111 22222222 00000000 11111111 11111111 11111111 11111111")
    nums = src["nums"]

    def strip(i, *tiles):
        nums[i : i + 4] = tiles

    strip(128, 119, 110, 125, 119)
    strip(132, 123, 124, 124, 124)
    strip(140, 121, 122, 122, 122)
    strip(144, 122, 122, 121, 122)
    strip(148, 119, 125, 110, 119)
    strip(156, 117, 117, 117, 117)
    strip(164, 118, 117, 117, 118)
    strip(168, 120, 120, 120, 120)
    strip(172, 118, 117, 117, 118)
    strip(176, 126, 126, 126, 120)
    strip(204, 123, 124, 123, 124)
    # Quieter segments on columns that extend down a large part of a wall.
    src["nums"][29] = 119
    src["attrs"][29] = 9
    src["nums"][37] = 119
    src["attrs"][37] = 13
    src["nums"][42] = 119
    src["attrs"][42] = 10

    def ink(*colors):
        return [r + (g << 5) + (b << 10) for r, g, b in colors]

    src["ink"][4] = ink((2, 2, 2), (4, 4, 4), (7, 7, 7), (12, 12, 11))
    src["ink"][1] = ink((4, 3, 2), (9, 6, 4), (13, 9, 6), (25, 20, 12))
    src["ink"][2] = ink((4, 4, 4), (9, 9, 9), (14, 14, 14), (28, 28, 28))
    src["ink"][0] = ink((3, 4, 2), (5, 6, 4), (6, 11, 2), (10, 15, 2))


if __name__ == "__main__":
    build("Soft", soft)
