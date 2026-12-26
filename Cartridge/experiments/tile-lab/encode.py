"""Assign palettes and optimize a flip-aware dictionary of 8x8 2bpp tiles."""

import argparse
from pathlib import Path
import numpy as np

D = Path("build/tile-lab")
GROUPS = ("entry", "computer", "zigzag", "stairs", "walk")
# RGB555, darkest to lightest within a palette. Five leave foreground and HUD room.
PALETTE = np.array(
    [
        [[2, 2, 2], [4, 4, 4], [6, 6, 6], [9, 9, 9]],
        [[6, 6, 6], [11, 11, 11], [16, 16, 16], [25, 25, 25]],
        [[3, 2, 2], [6, 5, 4], [10, 7, 5], [15, 12, 9]],
        [[1, 2, 1], [3, 4, 2], [5, 6, 4], [7, 10, 4]],
        [[1, 1, 5], [2, 3, 11], [6, 6, 7], [14, 10, 6]],
        [[5, 4, 3], [9, 7, 5], [14, 11, 9], [18, 18, 17]],
        [[3, 3, 3], [10, 8, 6], [15, 14, 14], [21, 8, 5]],
        [[3, 4, 3], [6, 6, 5], [9, 10, 9], [15, 16, 16]],
    ],
    dtype="i4",
)
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])


def cells(im):
    return (
        im.reshape(-1, 14, 8, 20, 8, 3).transpose(0, 1, 3, 2, 4, 5).reshape(-1, 64, 3)
    )


def picture(p):
    return (
        p.reshape(-1, 14, 20, 8, 8, 3)
        .transpose(0, 1, 3, 2, 4, 5)
        .reshape(-1, 112, 160, 3)
    )


def variants(lib):
    a = lib.reshape(-1, 8, 8)
    return np.stack([a, a[:, :, ::-1], a[:, ::-1], a[:, ::-1, ::-1]]).reshape(-1, 64)


def assign(image, palette, dither):
    # Build a small table of RGB errors for every 15-bit color. Select one
    # palette per tile before applying any fixed, screen-locked dither.
    c = np.arange(32768)[:, None] >> np.array([0, 5, 10]) & 31
    err = (((c[:, None, None, :] - palette) ** 2) * [3, 4, 2]).sum(3).astype("i4")
    cost = err.min(-1)
    flat = cells(image)
    ids = np.empty(len(flat), "u1")
    shaped = np.empty((len(flat), 64), "f")
    y = np.arange(64)
    offsets = np.tile((BAYER - 7.5) / 16.0, (2, 2)).ravel()
    for first in range(0, len(flat), 8192):
        rows = slice(first, first + 8192)
        pixels = flat[rows].astype("i4")
        key = ((pixels + 4) // 8).clip(0, 31) @ [1, 32, 1024]
        k = cost[key].sum(1).argmin(-1)
        ids[rows] = k
        colors = palette[k, None, :, :].astype("f") * 8
        # Continuous level on the piecewise RGB ramp. Preserve third-color
        # edges by choosing whichever of the three segments fits best.
        a = colors[:, :, :-1]
        step = colors[:, :, 1:] - a
        diff = pixels[:, :, None, :].astype("f") - a
        t = ((diff * step).sum(3) / (step * step).sum(3)).clip(0, 1)
        res = diff - t[:, :, :, None] * step
        index = (res * res).sum(3).argmin(2)
        model = t[np.arange(len(t))[:, None], y, index] + index
        shaped[rows] = np.clip(model + offsets * dither, 0, 3)
    return ids, shaped


def closest(target, book):
    # Find the least squared error over 4 orientations; tile IDs are the
    # low part of the result. Split into blocks to cap working memory.
    orient = variants(book).astype("f")
    norm = (orient * orient).sum(1)
    matches = np.empty(len(target), "i4")
    op = np.ascontiguousarray(-2.0 * orient.T, dtype="f")
    for start in range(0, len(target), 2048):
        rows = slice(start, start + 2048)
        delta = target[rows] @ op
        delta += norm
        matches[rows] = delta.argmin(1)
    return matches


def train(values, limit, iterations=8):
    rng = np.random.default_rng(341)
    # Reserve solids and level discontinuities at all horizontal cuts.
    solids = np.repeat(np.arange(4), 64).reshape(4, 64)
    core = [*solids]
    for a, b in [(0, 1), (1, 2), (2, 3), (0, 2), (1, 3), (0, 3)]:
        for k in range(1, 8):
            img = np.where(np.arange(8) < k, a, b)
            core.extend([np.repeat(img, 8), np.tile(img, 8)])
    n = len(core)
    sample = values[rng.choice(len(values), min(20000, len(values)), replace=False)]
    rounded = np.rint(sample).astype("u1")
    lib = np.asarray(core, dtype="u1")
    # Seed hard transitions first; update projects cluster means to 2bpp.
    for turn in range(iterations):
        index = closest(sample, lib)
        flip = index // len(lib)
        labels = index % len(lib)
        placed = variants(sample).reshape(4, len(sample), 64)[
            flip, np.arange(len(flip))
        ]
        means = np.zeros((len(lib), 64), "f")
        np.add.at(means, labels, placed)
        pop = np.bincount(labels, minlength=len(lib))
        means /= pop.clip(1)[:, None]
        use = np.flatnonzero(pop >= 2)
        err = ((placed - lib[labels]) ** 2).sum(1) - ((sample - rounded) ** 2).sum(1)
        keep = np.vstack([core, np.rint(means[use[use >= n]])]).astype("u1")
        missing = limit - len(keep)
        if missing:
            # Re-seed empty clusters only from compressible missed detail.
            prob = err.clip(0.00001)
            keep = np.vstack(
                [
                    keep,
                    rounded[
                        rng.choice(
                            len(prob), missing, replace=False, p=prob / prob.sum()
                        )
                    ],
                ]
            )
        lib = keep
    return lib


def encode2bpp(lib):
    rows = lib.reshape(-1, 8, 8)
    planes = np.stack([rows & 1, rows >> 1], axis=2)
    return np.packbits(planes, axis=3).reshape(*lib.shape[:-1], 16)


def encode(rgb, groups, palette, dither, lib, extra, labels, shapes):
    index = closest(shapes, lib)
    level = variants(lib)[index]
    ids = index % len(lib)
    attr = labels + ((index // len(lib)) * 32)
    pack = {}
    if extra:
        assert len(lib) in (456, 480)
        slots_free = 512 - len(lib)
        # The replacements are shared by the frame. Spend slots on the
        # largest losses, measured in color space before and after mapping.
        c = cells(rgb).astype("f")
        exact = np.rint(shapes).astype("u1")

        def loss(idx):
            e = (palette[labels[:, None], idx] * 8 - c).astype("f")
            return (e * e).sum((1, 2))

        improvement = (loss(level) - loss(exact)).reshape(-1, 280)
        spots = np.argsort(-improvement, axis=1)[:, :slots_free]
        slots = spots + 280 * np.arange(len(spots))[:, None]
        good = improvement[np.arange(len(spots))[:, None], spots] > 0
        ix = slots[good]
        ids[ix] = len(lib) + np.where(good)[1]
        attr[ix] = labels[ix]
        level[ix] = exact[ix]
        pack["extra"] = encode2bpp(exact[slots])
    maps = (
        np.stack([ids & 255, attr + 8 * (ids >> 8)], axis=1)
        .reshape(-1, 14, 20, 2)
        .transpose(0, 3, 1, 2)
        .astype("u1")
    )
    return dict(
        maps=maps,
        tiles=encode2bpp(lib),
        palette=(palette @ [1, 32, 1024]).astype("<u2"),
        groups=groups,
        **pack,
    ), picture((palette[labels[:, None], level] * 8).astype("u1"))


def inputs(groups):
    parts = [dict(np.load(D / (g + "-source.npz"))) for g in groups]
    return [np.concatenate([p[k] for p in parts]) for k in ("rgb", "groups")]


def run(tag, T, P, dither, extra, live):
    # Never train on audit poses. Reserve the upper landing and multiple
    # other regions for evaluation. The exact first-level camera groups serve
    # as a motion benchmark and as training data for the resident library.
    rgb, group = inputs(GROUPS)
    pal = PALETTE[:P]
    target = rgb if live else rgb[::4]
    k, z = assign(target, pal, dither)
    book = train(z, T)
    print(tag, "trained", len(book), flush=True)
    if live:
        pack, pic = encode(rgb, group, pal, dither, book, False, k, z)
        np.savez(D / f"{tag}-live.npz", **pack)
        np.savez_compressed(D / f"{tag}-motion.npz", frames=pic)
    test, names = inputs(["audit"])
    k, z = assign(test, pal, dither)
    pack, pic = encode(test, names, pal, dither, book, extra, k, z)
    pack["palette"] = np.pad(pack["palette"], ((0, 8 - P), (0, 0)))
    np.savez(D / f"{tag}.npz", **pack)
    np.savez_compressed(D / f"{tag}-estimate.npz", frames=pic)
    print(tag, "mean RGB loss", np.abs(test.astype("f") - pic).mean(), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tag")
    p.add_argument("tiles", type=int)
    p.add_argument("palettes", type=int)
    p.add_argument("dither", type=float)
    p.add_argument("--extra", action="store_true")
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    run(args.tag, args.tiles, args.palettes, args.dither, args.extra, args.live)
