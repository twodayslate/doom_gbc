"""Compile the live writer's tile pairs to a 64-class, half-tile compositor.

The inputs are the linked grid writer and the shared CGB atlas. Neither camera
positions nor comparison images enter the fit. Identical tiles bypass the
compositor on the cartridge. Its output is also legal input to the next join.
"""

import numpy as np

from encode import variants
from native import pixels
from shared import NATIVE_COLORS, SLOTS

PAGE = 0x4000
WET = 6
# Keep class membership palette-specific: lighting and liquid can change
# independently after fitting. Give the brighter metal ramp more headroom.
COUNTS = {5: 10, 2: 18, 1: 14, 0: 5, 3: 5, WET: 12}


def _key(tile, attr):
    return (((attr & 0x60) >> 1) | (attr & 15)) * 256 + tile


def _sources(rom):
    """Bank 118, including local projected strips and both deck orientations."""
    start = 118 * PAGE
    cells = np.frombuffer(rom, "u1", 2048, start + 0xC00).reshape(8, 128, 2)
    strips = np.frombuffer(rom, "u1", 7168, start + 0x2400).reshape(14, 2, 256)
    # Exclude the remap, bank trampoline and page selectors embedded in
    # the $50/$51 pages. The mirror path XORs X flip on the 153..206 tags.
    mirrored = cells[4:6, 25:79].reshape(-1, 2)
    surfaces = np.concatenate(
        [
            cells[:4, :121].reshape(-1, 2),
            cells[4, 16:21],
            cells[4, 23:105],
            mirrored,
            mirrored ^ [0, 32],
            cells[5, 80:108],
            cells[5, 112:120],
            cells[6:].reshape(-1, 2),
        ]
    )
    surfaces = surfaces[surfaces[:, 0] != 0]
    # Balance the static surface tables against all 256 projected strips.
    return np.concatenate(
        [strips.transpose(0, 2, 1).reshape(-1, 2), np.repeat(surfaces, 3, axis=0)]
    ).astype("i4")


def _library(rom):
    atlas = 498 * PAGE
    ink = variants(pixels(np.frombuffer(rom, "u1", 3840, atlas)))
    colors = np.frombuffer(rom, "<u2", 20, atlas + 3840).reshape(5, 4)
    rgb = np.zeros((8, 4, 3), "i4")
    rgb[NATIVE_COLORS] = (colors[:, :, None] >> [0, 5, 10]) & 31
    rgb[WET] = [[3, 3, 2], [8, 6, 4], [1, 5, 1], [2, 8, 1]]
    bank, tile = np.tile(np.array(SLOTS, "i4").T, 4)
    attr = bank | np.repeat(np.arange(4), len(SLOTS)) * 32
    cells = np.concatenate([np.stack([tile, attr | p], 1) for p in COUNTS])
    pal = cells[:, 1] & 7
    ink = np.tile(ink, (len(COUNTS), 1))
    # Additional wet/dry error protects the outline even on dark frames
    # when RGB alone makes green liquid and a concrete bank look similar.
    mask = (pal[:, None] == WET) & (ink >= 2)
    features = np.concatenate([rgb[pal[:, None], ink], mask[:, :, None] * 24], 2)
    # Ink 3 in palette 3 is also used by the HUD. Never emit it.
    safe = (pal != 3) | ~(ink == 3).any(1)
    return cells, features.reshape(-1, 8, 8, 4), safe


def _classes(features, weights, count):
    """Deterministic weighted medoids, then assign even unused atlas entries."""
    used = np.flatnonzero(weights)
    x = features.reshape(len(features), -1).astype("f")
    # The largest 256-term integer dot product is exact in binary32.
    sq = (x * x).sum(1).astype("i4")
    d = sq[:, None] + sq[used] - 2 * (x @ x[used].T).astype("i4")
    training = d[used]
    w = weights[used]
    best = np.full(len(used), 2**30, "i4")
    centers = []
    for _ in range(count):
        costs = np.minimum(training, best) @ w
        k = int(costs.argmin())
        assert k not in centers
        centers.append(k)
        np.minimum(best, training[k], out=best)
    for _ in range(12):
        groups = training[centers].argmin(0)
        updated = []
        for i in range(count):
            members = np.flatnonzero(groups == i)
            cost = training[np.ix_(members, members)] @ w[members]
            updated.append(members[cost.argmin()])
        if centers == updated:
            break
        centers = updated
    return d[:, centers].argmin(1)


def _join(features, weights, labels, palettes, cells, safe):
    """Minimize weighted squared half-image errors over the actual CGB atlas."""
    # A class mean minimizes squared error. Retain numerators and weights
    # separately so the final native choice has no centroid rounding error.
    total = np.zeros(64, "i8")
    np.add.at(total, labels, weights)
    assert total.min() > 0

    def costs(half):
        image = features[:, :, half].reshape(len(features), -1).astype("i8")
        sums = np.zeros((64, image.shape[1]), "i8")
        np.add.at(sums, labels, image * weights[:, None])
        return total[:, None] * (image * image).sum(1) - 2 * (sums @ image.T)

    left = costs(slice(0, 4))
    right = costs(slice(4, 8))
    joined = np.empty((64, 64, 2), "u1")
    p = cells[:, 1] & 7
    for i, a in enumerate(palettes):
        # A tile can use one of the two input ramps. A liquid boundary
        # always uses ramp 6, which also has two dry inks for the bank.
        allowed = (p == a) | (p == palettes[:, None])
        allowed &= ((a == WET) | (palettes[:, None] == WET)) == (p == WET)
        error = left[i] * total[:, None] + right * total[i]
        error[:, ~safe] = 2**62
        error[~allowed] = 2**62
        best = error.argmin(1)
        assert safe[best].all() and allowed[np.arange(64), best].all()
        joined[i] = cells[best]
    return joined


def tables(rom: bytes) -> tuple[bytes, bytes]:
    """Return 64 attribute pages, then 4 KiB of IDs and 4 KiB of attributes."""
    cells, features, safe = _library(rom)
    keys = _key(*cells.T)
    assert np.unique(keys).size == len(cells)
    src = _sources(rom)
    assert not (src[:, 1] & 0x90).any()
    hist = np.bincount(_key(*src.T), minlength=PAGE)
    weights = hist[keys]
    assert weights[safe].sum() == len(src)
    labels = np.empty(len(cells), "u1")
    palettes = np.repeat(list(COUNTS), list(COUNTS.values()))
    assert len(palettes) == 64
    first = 0
    for p, count in COUNTS.items():
        use = (cells[:, 1] & 7) == p
        labels[use] = first + _classes(features[use], weights[use], count)
        first += count
    classes = np.zeros(PAGE, "u1")
    classes[keys] = labels
    joined = _join(features, weights, labels, palettes, cells, safe)
    assert (palettes[classes[keys]] == (cells[:, 1] & 7)).all()
    return classes.tobytes(), joined.transpose(2, 0, 1).tobytes()


def check(rom):
    """Check the packed byte order and fitting direction on synthetic joins."""
    a, b = tables(rom)
    assert len(a) == PAGE and len(b) == PAGE // 2
    assert (a, b) == tables(rom)
    cells, features, safe = _library(rom)
    indices = {tuple(c): i for i, c in enumerate(cells.tolist())}
    labels = np.array(
        [a[256 * ((attr >> 5) * 16 + (attr & 15)) + t] for t, attr in cells.tolist()]
    )
    ramp = np.repeat(list(COUNTS), list(COUNTS.values()))
    assert set(labels) == set(range(64))
    assert (ramp[labels] == (cells[:, 1] & 7)).all()
    pairs = np.empty((64, 64), "i4")
    for k in range(4096):
        i, j = divmod(k, 64)
        tile, attr = b[k], b[k + 4096]
        n = indices[tile, attr]
        assert safe[n] and (attr & 7) in (ramp[i], ramp[j])
        assert ((attr & 7) == WET) == (WET in (ramp[i], ramp[j]))
        pairs[i, j] = n

    src = np.array([indices[tuple(c)] for c in _sources(rom).tolist()])
    left, right = np.random.default_rng(90).choice(src, size=(2, 20000))
    left, right = left[left != right], right[left != right]
    rgb = features[:, :, :, :3]
    want = rgb[left].copy()
    want[:, :, 4:] = rgb[right, :, 4:]

    def score(ids):
        return float((np.abs(rgb[ids] - want).max(3) <= 2).mean())

    actual = score(pairs[labels[left], labels[right]])
    reverse = score(pairs[labels[right], labels[left]])
    assert actual > max(score(left), score(right), reverse)
    print(f"All 4096 joins valid. Synthetic half-tile RGB555 ±2: {actual:.2%}")


if __name__ == "__main__":
    from pathlib import Path

    check(Path("build/shared-v90/grid/grid.gbc").read_bytes())
