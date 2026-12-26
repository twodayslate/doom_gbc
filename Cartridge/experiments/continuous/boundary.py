"""Preserve the fractional coverage of ledges in the lower five tile rows."""

import numpy as np
import dictionary as lib
from project import OUT, PATH


def fit(src):
    book, nums, attrs, records = (src[k] for k in ("book", "nums", "attrs", "records"))
    # Keep the bevel on upright supports. A one-tile brown infill between
    # two rails can span the whole field of view, so give it a flat finish.
    for start, stop in ((0, 5), (5, 9)):
        upright = book[start:stop] == 29
        isolated = upright.copy()
        isolated[1:] &= ~upright[:-1]
        isolated[:-1] &= ~upright[1:]
        book[start:stop][isolated] = 67
    # Recover a separate coverage map for each complete column, before
    # combining them into spans. The same span can represent many heights.
    with np.load(OUT / "world-rays.npz") as f:
        image = f["image"]
    ix = src["index"].ravel()
    a = image[:, (np.arange(64)[:, None] * 8 + [-3, -1, 1, 3]) % 512, 36:]
    a = a.reshape(len(ix), 4, 5, 4).transpose(0, 2, 3, 1)
    counts = np.bincount(ix, minlength=4096)
    h = np.stack(
        [
            np.bincount(ix, weights=v == PATH, minlength=4096)
            for v in a.reshape(-1, 80).T
        ],
        axis=1,
    ).reshape(4096, 5, 4, 4)
    # Hardware tiles shared between bright and dark boundaries.
    art, number, bank = lib.resident()
    shapes = art[(number >= 224) & (bank == 0)]
    active = set(book.ravel()) | set(src["planes"].ravel())
    codes, stencils = [], []
    for k in sorted(active):
        if k >= 128 or attrs[k] & 15 != 1 or nums[k] < 224:
            continue
        tile = shapes[nums[k] - 224]
        if attrs[k] & 32:
            tile = tile[:, ::-1]
        if attrs[k] & 64:
            tile = tile[::-1]
        stencils.append(tile)
        codes.append(k)
    free = sorted(set(range(128)) - active) + [
        i for i in range(212, 252, 4) if i not in active
    ]
    for flip in (0, 64):
        for cut in (4, 2, 6, 3, 5, 1, 7):
            sample = shapes[cut]
            if flip:
                sample = sample[::-1]
            if not free or any(np.array_equal(sample, t) for t in stencils):
                continue
            k = free.pop(0)
            width = 1 if k < 128 else 4
            nums[k : k + width] = 224 + cut
            attrs[k : k + width] = 1 + flip
            stencils.append(sample)
            codes.append(k)
    stencils.extend([np.ones((8, 8)), np.zeros((8, 8))])
    codes.extend((184, 140))
    stencils = np.asarray(stencils)

    def classify(p):
        # 8 subpixel rows, avoiding serration on near-horizontal lines.
        return np.square(p.repeat(2, axis=0).repeat(2, axis=1) - stencils).sum((1, 2))

    def suggest(keys, original):
        den = counts[keys].sum()
        target = h[keys].sum(0) / den
        result = original.copy()
        score = 0.0
        for y, p in enumerate(target):
            old = original[y]
            if p.mean() < 0.12 or old not in (*codes, 67, 180, 79, 168):
                continue
            err = classify(p)
            idx = err.argmin()
            if codes[idx] == 140:
                continue
            prev = codes.index(old) if old in codes else (-2 if old == 67 else -1)
            gain = err[prev] - err[idx]
            if gain > 1.75:
                result[y] = codes[idx]
                score += gain * den
        return result, score

    groups = records[:, 2].copy()
    extra = sorted(set(range(256)) - set(groups))
    ranked = []
    for col in np.unique(groups):
        keys = np.flatnonzero(groups == col)
        if not h[keys].any():
            continue
        original = book[9:, col]
        best, _ = suggest(keys, original)
        book[9:, col] = best
        for k in keys:
            nxt, gain = suggest([k], best)
            if gain > 0:
                ranked.append((gain, k, tuple(nxt)))
    spans = {tuple(book[9:, j]): j for j in set(groups)}
    for _, k, values in sorted(ranked, reverse=True):
        if values not in spans:
            if not extra:
                continue
            j = extra.pop(0)
            spans[values] = j
            book[9:, j] = values
        records[k, 2] = spans[values]
    print("Bottom spans reassigned", np.sum(groups != records[:, 2]))
