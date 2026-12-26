"""Joint pattern/palette search with bounded stabilization along a walk or turn."""

import numpy as np
from encode import (
    assign,
    train,
    encode2bpp,
    variants,
    cells,
    picture,
    D,
    GROUPS,
    inputs,
    PALETTE,
)


def grade(rgb):
    # Lift dark rooms and keep thin floor seams legible at native size.
    out = np.empty_like(rgb)
    for i in range(0, len(rgb), 48):
        src = rgb[i : i + 48].astype("f")
        low = src
        for axis in [1, 2]:
            pads = [(0, 0)] * 4
            pads[axis] = (2, 2)
            p = np.pad(low, pads, mode="edge")
            low = (
                sum(
                    p.take(np.arange(low.shape[axis]) + k, axis=axis) * a
                    for k, a in enumerate([1, 2, 3, 2, 1])
                )
                / 9.0
            )
        lift = src + np.maximum(0.0, (128 - src) * 0.19) + 0.56 * (src - low)
        out[i : i + 48] = lift.clip(0, 248)
    return out


def dictionary(lib, pal):
    patterns = variants(lib)
    table = (pal[:, patterns, :] * 8).reshape(-1, 64, 3).astype("f")
    flat = table.reshape(len(table), -1)
    # Include per-pixel color and tile mean.
    # Transpose once, then turn each block into a matrix product.
    q = flat.reshape(-1, 64, 3)
    op = q + 0.48 * q.mean(1, keepdims=True)
    op = op.reshape(len(table), -1)
    norm = (op * flat).sum(1)
    return table, np.ascontiguousarray(-2.0 * op.T), norm


def edge_cost(table):
    # Only the library contributes to this term. Interactive play reuses
    # the same 4,800 patterns on every camera update.
    tile = table.reshape(-1, 8, 8, 3)
    return np.stack([tile.var(i).mean((1, 2)) for i in (1, 2)])


def choose(rgb, cache, preserve=False, *, pen=None):
    table, op, norm = cache
    src = cells(rgb).reshape(-1, 192)
    best = np.empty(len(src), "i4")
    if preserve and pen is None:
        # Reject artificial waviness on an axis along which the projected
        # surface is flat. Only apply to strong, nearly parallel ridges.
        pen = edge_cost(table)

    for i in range(0, len(src), 1024):
        ix = slice(i, i + 1024)
        errors = src[ix].astype("f") @ op
        errors += norm
        if preserve:
            data = src[ix].reshape(-1, 8, 8, 3).astype("f")
            v = np.stack([data.var(i).mean((1, 2)) for i in (1, 2)], axis=1)
            direction = (v < 18) & (v[:, ::-1] > v * 4 + 24)
            for a in (0, 1):
                errors[direction[:, a]] += pen[a] * 260.0
        best[ix] = errors.argmin(1)
    return best.reshape(-1, 280)


def stabilize(rgb, best, group, table):
    # Dynamic programming per hardware cell. Reuse the neighboring tile
    # when the RGB error is small. Both directions read the same saved map.
    # Optimize on the residual so real movement remains inexpensive.
    src = cells(rgb).reshape(-1, 280, 192).astype("f")
    flat = table.reshape(len(table), -1)
    ids = np.arange(len(best))
    left = ids - 1
    right = (ids + 1) % len(ids)
    if group == "walk":
        left[0] = 0
        right[-1] = len(ids) - 1
    cand = np.stack((best, best[left], best[right]), 2)
    initial = flat[cand[0]] - src[0, :, None]
    score = np.mean(initial * initial, 2)
    previous = initial
    path = []
    for i in range(1, len(best)):
        current = flat[cand[i]] - src[i, :, None]
        cost = np.mean(current * current, 2)
        # Penalize plateaus changing color on an almost stationary surface.
        diff = previous[:, :, None, :] - current[:, None, :, :]
        jump = np.mean(diff * diff, 3)
        value = (
            score[:, :, None]
            + 0.76 * jump
            + 25.0 * (cand[i - 1, :, :, None] != cand[i, :, None, :])
        )
        path.append(value.argmin(1))
        score = value.min(1) + cost
        previous = current
    use = score.argmin(1)
    result = best.copy()
    for i in range(len(best) - 1, -1, -1):
        result[i] = cand[i, np.arange(280), use]
        if i:
            use = path[i - 1][np.arange(280), use]
    return result


def emit(rgb, names, lib, pal, cache, tag, mode):
    index = choose(rgb, cache, tag.startswith("rails"))
    if mode == "steady":
        for name in GROUPS:
            where = names == name
            index[where] = stabilize(rgb[where], index[where], name, cache[0])
    flip = (index // len(lib)) % 4
    maps = (
        np.stack([index % len(lib), flip * 32 + index // (4 * len(lib))], axis=1)
        .reshape(-1, 2, 14, 20)
        .astype("u1")
    )
    padded = (
        pal if mode != "audit" else np.pad(pal, ((0, 8 - len(pal)), (0, 0), (0, 0)))
    )
    np.savez(
        D / (tag + ".npz"),
        maps=maps,
        tiles=encode2bpp(lib),
        palette=(padded @ [1, 32, 1024]).astype("<u2"),
        groups=names,
    )
    pic = picture(cache[0][index].astype("u1"))
    print(
        tag,
        "mean error against projection",
        np.abs(rgb.astype("f") - pic).mean(),
        flush=True,
    )
    suffix = "-estimate" if mode == "audit" else "-output"
    np.savez_compressed(D / (tag + suffix + ".npz"), frames=pic)


def run(name, bright, steady):
    rgb, names = inputs(GROUPS)
    test, views = inputs(["audit"])
    pal = PALETTE[:5].copy()
    if bright:
        pal[:] = [
            [[3, 3, 3], [6, 6, 6], [8, 8, 8], [12, 12, 12]],
            [[6, 6, 6], [11, 11, 11], [16, 16, 16], [25, 25, 25]],
            [[4, 3, 3], [8, 6, 5], [12, 9, 6], [17, 14, 11]],
            [[3, 4, 3], [5, 6, 4], [8, 9, 6], [6, 12, 4]],
            [[2, 3, 6], [3, 4, 13], [7, 8, 9], [16, 11, 7]],
        ]
        rgb = grade(rgb)
        test = grade(test)
    _, shapes = assign(rgb[::3], pal, 0.22)
    lib = train(shapes, 240, 12)
    cache = dictionary(lib, pal)
    emit(test, views, lib, pal, cache, name, "audit")
    emit(rgb, names, lib, pal, cache, name + "-live", "steady" if steady else "normal")


if __name__ == "__main__":
    import sys

    for tag in sys.argv[1:]:
        assert tag in ("lit", "calm", "joint")
        run(tag, tag == "lit", tag != "joint")
