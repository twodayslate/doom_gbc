"""Compile 8,192 material patterns and assign one optional detail per unique column."""

import numpy as np
import dictionary as lib
from project import OUT, DENSE
from pack import NAMES, build


def shades(p, ink):
    # Original procedural lighting in material order. Deliberately separate
    # planes, wall returns, stair noses, pools and bridge surfaces in value.
    pal = np.array([5, 5, 5, 5, 1, 1, 2, 1, 5, 3, 0, 1, 2, 2, 3, 0])
    dark = np.array([1, 1, 2, 0, 1, 0, 1, 2, 0, 1, 2, 1, 1, 3, 1, 0])
    light = np.array([1, 1, 2, 1, 1, 1, 2, 2, 0, 1, 3, 1, 2, 3, 1, 1])
    rgb = ((ink[:, :, None] >> np.array([0, 5, 10])) & 31).astype("i2")
    slots = np.array([0, 1, 2, 3, 5])
    use = np.searchsorted(slots, pal)
    m = p.reshape(-1, 4, 4).repeat(2, axis=1).repeat(2, axis=2)
    y, x = np.indices((8, 8))
    value = np.where((x == 1) | (y == 5), light[m], dark[m])
    value[(m == 7) & (np.roll(m, 1, 1) == 7) & (y > 0)] = 0
    targets = rgb[use[m], value]
    # Choose one legal CGB palette for each tile. For a boundary between
    # different material groups, keep a visible luminance step.
    group = lib.GROUP[m]
    boundary = np.zeros_like(m, dtype=bool)
    boundary[:, 1:] |= group[:, 1:] != group[:, :-1]
    boundary[:, :, 1:] |= group[:, :, 1:] != group[:, :, :-1]
    best = np.full(len(p), 2**30)
    art = np.zeros_like(m)
    attr = np.zeros(len(p), "u1")
    for idx, colors in enumerate(rgb):
        dist = np.abs(targets[:, :, :, None, :] - colors).sum(-1)
        values = dist.argmin(3).astype("u1")
        loss = dist.min(3).sum((1, 2))
        flat = (values == np.roll(values, 1, axis=1)) & (
            values == np.roll(values, 1, axis=2)
        )
        loss += 8 * (flat & boundary).sum((1, 2))
        better = loss < best
        attr[better] = slots[idx] + 8
        art[better] = values[better]
        np.minimum(best, loss, out=best)
    data = np.packbits(np.stack([art & 1, (art >> 1) & 1], axis=2), axis=-1).reshape(
        len(p), 16
    )
    return data, attr


def reserve(base):
    # Reserve one tile for tags and two disjoint groups of four for uploads.
    # Preserve the door latch and the console lights in relocated slots.
    atlas = base["atlas"].reshape(18, 16)
    atlas[[0, 6]] = atlas[[13, 16]]
    atlas[9:] = 255
    nums, attrs = base["nums"], base["attrs"]
    old = nums.copy()
    for src, dest, bank in [
        (110, 0, 0),
        (116, 52, 0),
        (119, 66, 8),
        (120, 96, 8),
        (121, 96, 8),
        (122, 1, 0),
        (123, 110, 8),
        (124, 84, 8),
        (125, 0, 0),
        (126, 116, 8),
        (127, 59, 0),
    ]:
        mask = (old == src) & ((attrs & 8) > 0)
        nums[mask] = dest
        attrs[mask] = (attrs[mask] & 247) | bank
    assert not np.any((nums >= 119) & (nums <= 127) & ((attrs & 8) > 0))


def nominate(patterns, attrs, counts, tiles, inv, n, edges):
    # For each shared column and row, find the most common exact member.
    # A detail that disagrees with most observations is worse than a fallback.
    rank = np.full(len(patterns), 8192, dtype="i4")
    chosen = np.argsort(-counts, kind="stable")[:8192]
    rank[chosen] = np.arange(8192)
    ids = rank[tiles]
    mixed = patterns[chosen].min(1) != patterns[chosen].max(1)
    hit = (ids < 8192) & np.r_[mixed, False][ids]
    col, y = np.nonzero(hit)
    key = (inv[col].astype("i8") * 14 + y) * 8192 + ids[col, y]
    words, freq = np.unique(key, return_counts=True)
    record, pat = words // (8192 * 14), words % 8192
    y = (words // 8192) % 14
    confidence = freq / np.bincount(inv)[record]
    shape = patterns[chosen].reshape(-1, 4, 4)
    groups = lib.GROUP[shape]
    structural = groups.min((1, 2)) != groups.max((1, 2))
    important = np.isin(shape, [7, 9, 10, 11, 12]).any((1, 2))
    strength = np.minimum(8, 16 - (shape == shape[:, 0:1, 0:1]).sum((1, 2)))
    if edges:
        priority = 18 + 90 * structural + 65 * important + 6 * strength
    else:
        priority = 30 + np.rint(12 * np.log2(counts[chosen])).clip(0, 210)
    score = np.where(confidence >= 0.55, np.rint(priority[pat] * confidence), 0)
    # Lexicographic ties favor the smaller row and then the lower pattern ID.
    order = np.lexsort((-words, score, record))
    chosen_idx = order[np.r_[np.diff(record[order]) != 0, True]]
    out = np.zeros((n, 4), "u1")
    r = chosen_idx[score[chosen_idx] > 0]
    a = pat[r]
    out[record[r]] = np.column_stack([score[r], a & 255, a >> 8, 16 * y[r] + attrs[a]])
    print(
        "nominated",
        len(a),
        "records",
        len(np.unique(a)),
        "pattern IDs,",
        round(100 * (out[inv, 0] > 0).mean(), 2),
        "% of columns",
    )
    return out


def make():
    assert DENSE
    base = dict(np.load(OUT / "densePaint.npz"))
    reserve(base)
    rays = dict(np.load(OUT / "dense.npz"))
    p, ii, f, _ = lib.tiles(rays, 80)
    chosen = np.argsort(-f, kind="stable")[:8192]
    pixels, attrs = shades(p[chosen], base["ink"])
    print(
        "8K coverage",
        f[chosen].sum() / len(ii),
        "distinct bitplanes",
        len(np.unique(pixels, axis=0)),
    )
    d = base.pop("data").reshape(-1, 4)
    records, inv = np.unique(d, axis=0, return_inverse=True)
    inv = inv.ravel()
    tiles = ii.reshape(-1, 14)
    poses = rays["poses"]
    # Freeze the five-area dictionaries. New data can append records,
    # but cannot change the shape selected for an existing column.
    for name in NAMES:
        if name == "Library" or name == "Edges":
            more = nominate(p, attrs, f, tiles, inv, len(records), name == "Edges")
            book = np.column_stack([records, more])
            index = inv
        if name == "Coverage":
            extra = dict(np.load(OUT / "additional.npz"))
            new, ix = np.unique(extra["data"], axis=0, return_inverse=True)
            ix = ix.ravel()
            lookup = {bytes(row): k for k, row in enumerate(records)}
            keep = np.array([bytes(row) not in lookup for row in new])
            lookup.update(
                {bytes(row): j + len(records) for j, row in enumerate(new[keep])}
            )
            # Use the very same pattern bank. Unseen patterns have no exact match.
            tab = {bytes(row): j for j, row in enumerate(p)}
            keys = np.array(
                [tab.get(bytes(t), len(p)) for t in extra["tiles"].reshape(-1, 16)]
            ).reshape(-1, 14)
            other = nominate(
                np.vstack([p, np.zeros((1, 16), "u1")]),
                attrs,
                np.r_[f, 0],
                keys,
                ix,
                len(new),
                True,
            )
            book = np.vstack([book, np.column_stack([new, other])[keep]])
            index = np.r_[inv, np.array([lookup[bytes(row)] for row in new])[ix]]
            poses = np.vstack([poses, extra["poses"]])
            assert np.array_equal(book[index[len(inv) :], :4], extra["data"])
        assert np.array_equal(book[index[: len(inv)], :4], d)
        if name == "Packed":
            base = dict(np.load(OUT / "densePaint.npz"))
            del base["data"]
            book = book[:, :4]
        np.savez(
            OUT / (name + ".npz"),
            **base,
            poses=poses,
            records=book,
            index=index.astype("<u2"),
            library=pixels if name != "Packed" else [],
        )
        print(name, len(poses), len(book), flush=True)
        build(name)


if __name__ == "__main__":
    make()
