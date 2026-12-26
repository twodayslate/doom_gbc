"""Fit plane, water and walkway edges without streaming new LCD patterns."""

import numpy as np
import dictionary as lib
from project import OUT, CEIL, FLOOR, POOL, PATH, SIDE, ALLOY, STEEL


def _coverage(src):
    # Each shared span can occur at many camera poses. Give every occurrence
    # a vote at each of the 4 x 4 material samples inside a hardware tile.
    with np.load(OUT / "world-rays.npz") as rays:
        image = rays["image"]
    columns = src["records"][src["index"].ravel()]
    assert len(columns) == len(image) * 64
    parts = [columns[:, k].astype(np.int32) * 16 for k in range(3)]
    result = np.empty((14, 256, 4, 4, 16), dtype=np.float32)
    for x, offset in enumerate((-3, -1, 1, 3)):
        bearings = (np.arange(64) * 8 + offset) % 512
        samples = image[:, bearings].reshape(-1, 14, 4)
        for y in range(14):
            span = parts[int(y >= 5) + int(y >= 9)]
            for row in range(4):
                histogram = np.bincount(
                    span + samples[:, y, row], minlength=4096
                ).reshape(256, 16)
                result[y, :, row, x] = histogram / np.maximum(
                    histogram.sum(1, keepdims=True), 1
                )
    return result


def refine(src):
    """Update the Relief material pass in place, leaving geometry and depth intact."""
    h = _coverage(src)
    book, nums, attrs = src["book"], src["nums"], src["attrs"]
    # Shared geometry previously switched between a green variant and the
    # regular overhead plane, creating vertical bars over one continuous roof.
    book[np.isin(book, [192, 89])] = 255
    q = h.mean((2, 3))
    book[:5][q[:5, :, CEIL] > 0.67] = 255
    # Use spare single-tile materials first. A four-tile strip can also
    # carry a single shape if it resolves identically at every yaw phase.
    used = set(book.ravel()) | set(src["planes"].ravel())
    spare = sorted(set(range(128)) - used)
    spare += [i for i in range(212, 252, 4) if i not in used]
    past = {(int(nums[j]), int(attrs[j])): j for j in sorted(used) if j < 128}

    def alias(tile, flags):
        if (tile, flags) in past:
            return past[tile, flags]
        if not spare:
            return None
        j = spare.pop(0)
        past[tile, flags] = j
        width = 1 if j < 128 else 4
        nums[j : j + width] = tile
        attrs[j : j + width] = flags
        return j

    # Suppress isolated wedges when a plane fills nearly the entire tile.
    for y in range(6, 14):
        ids = book[y]
        mask = (q[y, :, FLOOR] > 0.74) & (ids >= 90) & (ids < 128)
        ids[mask] = 255
    patterns, numbers, banks = lib.resident()
    slopes = patterns[(numbers >= 224) & (banks == 0)]
    assert len(slopes) == 32
    shapes = np.concatenate(
        [slopes, slopes[:, :, ::-1], slopes[:, ::-1], slopes[:, ::-1, ::-1]]
    ).astype(float)

    def slope(mask, palette, offset=0):
        # Leave vertical jambs alone. Near-horizontal borders need a level
        # cut or the same diagonal would repeat across a whole stretch.
        mean = mask.mean(1)
        if abs(mean[:2].mean() - mean[2:].mean()) < 0.18:
            return None
        ideal = (mask >= 0.5).repeat(2, 0).repeat(2, 1)
        error = ((shapes - ideal) ** 2).sum((1, 2))
        if abs(mask[:, :2].mean() - mask[:, 2:].mean()) < 0.2:
            error.reshape(4, 32)[:, 8:] = np.inf
        k = int(error.argmin())
        if error[k] > 15:
            return None
        return alias(k % 32 + 224 + offset, palette + 32 * (k // 32))

    # Cold surfaces use tones 1 and 2, with the same silhouettes as
    # the 0 and 1 patterns one row higher in the hardware atlas.
    walls = q[..., ALLOY] + q[..., SIDE] + q[..., STEEL]
    for material, palette, offset in [(POOL, 3, -32), (CEIL, 2, 0), (PATH, 1, 0)]:
        area = q[..., material]
        if material == POOL:
            candidates = (area > 0.15) & (area < 0.85) & (q[..., SIDE] >= 0.1)
            candidates[:8] = False
        elif material == CEIL:
            candidates = (area > 0.16) & (area < 0.77) & (walls >= 0.18)
            candidates[6:] = False
        else:
            candidates = (area > 0.1) & (area < 0.9) & ((book < 90) | (book >= 128))
            candidates[:8] = False
        for y, x in np.argwhere(candidates):
            mask = h[y, x, :, :, material]
            value = slope(mask if material == PATH else 1 - mask, palette, offset)
            if value is not None:
                book[y, x] = value

    # Compare only entries within one vertical span. The next span is
    # independently indexed and its column number has no spatial meaning.
    for y in (6, 7, 8, 10, 11, 12, 13):
        broad = (book[y] == 152) & (book[y - 1] == 58)
        book[y, broad] = 58

    def art(k, p):
        src["atlas"].reshape(18, 16)[k - 110] = np.frombuffer(
            lib.encode(lib.pattern(*p.split())), "u1"
        )

    art(127, "22222222 11111111 11111111 11111111 11111111 11111111 11111111 00000000")
    art(120, "00000000 00000000 00000000 00000000 00000000 00000000 00000000 00000000")
    art(118, "22222222 11111111 11111111 11111111 11111111 11111111 11111111 00000000")
    art(117, "22222222 11111111 10001111 10001111 11111111 11111111 11111111 00000000")
    art(119, "22222222 22222222 22222222 22222222 22222222 22222222 22222222 22222222")
    art(125, "11222110 11221110 11222110 11222111 11222110 11221110 11222110 11221111")
    # Uninterrupted rails, a pair of short recesses and full-width hazard bands.
    nums[164:168] = [118, 117, 117, 118]
    nums[156:160] = 118
    nums[172:176] = [118, 117, 118, 118]
    nums[176:180] = 126
    nums[132:136] = [123, 124, 124, 123]
    nums[204:208] = [123, 124, 124, 123]
    nums[34], attrs[34] = 110, 10

    def ink(*colors):
        return [r + (g << 5) + (b << 10) for r, g, b in colors]

    src["ink"][3] = ink((1, 1, 5), (1, 2, 10), (7, 6, 5), (7, 10, 22))
    src["ink"][2] = ink((4, 4, 4), (9, 9, 9), (13, 13, 13), (26, 26, 25))
