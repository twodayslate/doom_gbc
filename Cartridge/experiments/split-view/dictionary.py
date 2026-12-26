"""Compile projected 8x8 cells into shared vertical span dictionaries."""

import numpy as np
from project import OUT, DOOR, HEIGHTS, DENSE, BEARINGS, PREFIX, RAYFILE
from scene import raw, sym
import struct

# Distance metric makes a change of surface more important than a change of ink.
GROUP = np.array([0, 1, 2, 2, 2, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], dtype="u1")
PENALTY = np.array([5, 4, 1, 1, 1, 1, 1, 6, 4, 7, 8, 7, 8, 4, 3, 2], dtype="u1")


def minimize(unique, counts, limit):
    # Each entry is a sequence of material samples from a finite surface.
    # Weighted farthest-first. A rare silhouette can displace a frequent shade.
    n = len(counts)
    w = counts**0.46
    group = GROUP[unique]
    weight = PENALTY[unique]
    best = np.full(n, 65535, np.int32)
    ix = np.zeros(n, "u1")
    sel = []
    for i in range(min(n, limit)):
        k = np.argmax(best * w)
        sel.append(k)
        cost = (
            (group != group[k]) * (weight + weight[k]) + (unique != unique[k]) * 2
        ).sum(axis=1, dtype=np.int32)
        ix[cost < best] = i
        np.minimum(best, cost, out=best)
    return np.array(sel), ix


def tiles(rays, N):
    # Fractional bearings flank the center ray. Each sample covers 8, 4 or 2 LCD pixels.
    offs = {20: [0, 0, 0, 0], 40: [-2, -2, 2, 2], 80: [-3, -1, 1, 3]}[N]
    idx = (np.arange(BEARINGS)[:, None] * (512 // BEARINGS) + offs) % 512
    a = (
        rays["image"][:, idx]
        .reshape(-1, 4, 14, 4)
        .transpose(0, 2, 3, 1)
        .copy()
        .reshape(-1, 16)
    )
    # Pre-aggregate repeated cells as 64-bit keys.
    key = (a[:, ::2] * 16 + a[:, 1::2]).copy().view("<u8").ravel()
    vals, ii, f = np.unique(key, return_inverse=True, return_counts=True)
    p = vals.view("u1").reshape(-1, 8)
    p = np.stack([p >> 4, p & 15], axis=-1).reshape(-1, 16)
    print(
        "tile patterns",
        len(f),
        "top254 coverage",
        np.sort(f)[-254:].sum() / len(ii),
        flush=True,
    )
    return p, ii, f, idx


# A small procedural pixel material library. Only hardware colors are
# shared with the base ROM. No framebuffer or PC image is an art input.
PAL = (
    np.array(
        [
            [(3, 4, 3), (9, 9, 6), (7, 15, 3), (14, 22, 5)],
            [(3, 2, 2), (9, 6, 4), (15, 11, 7), (25, 20, 12)],
            [(3, 3, 3), (9, 9, 8), (14, 14, 14), (24, 24, 24)],
            [(1, 2, 4), (3, 4, 9), (5, 10, 18), (11, 23, 28)],
            [(2, 2, 3), (6, 6, 7), (10, 10, 11), (15, 15, 15)],
        ]
    )
    * 8
)


def pattern(*rows):
    return np.array([list(map(int, r)) for r in rows], dtype="u1")


def encode(tile):
    return bytes(
        sum((int(i) >> bit & 1) << (7 - x) for x, i in enumerate(line))
        for line in tile
        for bit in (0, 1)
    )


# These eighteen designs occupy only the unused slots of bank one.
# The other patterns are the base renderer's resident primitive shapes.
def artwork():
    f = "11111111"
    b = "00000000"
    p = "22222222"
    return [
        pattern(*([b] * 7 + ["10000000"])),
        pattern(*([b] * 8)),
        pattern(*([b] * 6 + ["01111111", b])),
        pattern(*(["01111111"] * 7 + [b])),
        pattern(*([f] * 7 + [b])),
        pattern(*(["00121110"] * 8)),
        pattern(*([f] * 7 + ["01110111"])),
        pattern(*([b, p] * 4)),
        pattern(*([b] * 8)),
        pattern(*([f] * 3 + ["11110111"] + [f] * 4)),
        pattern(
            "02002202",
            "22222222",
            "20222220",
            "22202222",
            "22022202",
            "22222022",
            "02222222",
            "22220222",
        ),
        pattern(*([f] * 6 + ["11101111", f])),
        pattern(*([p] * 7 + ["21222222"])),
        pattern(b, f, "23333332", "33333333", "33333333", "23333332", f, b),
        pattern(
            b, "00010000", "00010000", "01010010", "00010000", "00010000", "00010000", b
        ),
        pattern(*(["10000000"] * 8)),
        pattern(b, "33330000", "33300003", "33000033", "30000333", "00003333", b, f),
        pattern(b, f, p, p, p, "21222212", f, b),
    ]


def resident():
    # The first bank also contains generated shapes. Use only stable ranges,
    # avoiding the slots that change during initialization or sprite loading.
    parts = []
    for name in ("_perf_atlases", "_perf_wall_edges"):
        b, h = struct.unpack_from("<BH", raw, sym[name] & 65535)
        i = b * 16384 + (h & 16383)
        parts.append(raw[i : i + (160 if name == "_perf_atlases" else 96) * 16])
    stable = np.r_[0:8, 38:69, 116:256]
    bits = np.unpackbits(
        np.frombuffer(b"".join(parts), dtype="u1").reshape(256, 8, 2), axis=-1
    )
    tiles = (bits[:, :, :8] + 2 * bits[:, :, 8:])[stable]
    source = np.concatenate([artwork(), tiles])
    ids = np.r_[110:128, stable]
    banks = np.where(np.arange(len(source)) < 18, 8, 0)
    return source, ids, banks


def match(originals, dictionary):
    # The 2-bit LCD makes a single palette choice per tile. Find the best
    # resident shape AND palette together, retaining transitions in mixed cells.
    pats, ids, banks = resident()
    pal = np.array([5, 2, 5, 5, 1, 1, 2, 1, 0, 3, 0, 1, 2, 2, 3, 0, 1, 2])
    slots = np.array([0, 1, 2, 3, 5])
    ink = np.array([np.flatnonzero(slots == j)[0] for j in pal])
    targets = PAL[ink[:, None, None], pats[:18]]
    allcolors = PAL[:, pats].astype("i2")
    attrs = np.zeros(256, "u1")
    nums = np.zeros(256, "u1")
    for j, tile in enumerate(originals):
        a = np.repeat(np.repeat(tile.reshape(4, 4), 2, 0), 2, 1)
        if np.all(a == a[0, 0]):
            k = a[0, 0]
            nums[j], attrs[j] = 110 + k, 8 + pal[k]
            continue
        y, x = np.indices((8, 8))
        want = targets[a, y, x].astype("i2")
        err = np.abs(allcolors - want).sum(axis=(2, 3, 4))
        # Do not pick diagonal primitives for vertical wall junctions.
        if (a == a[0]).all():
            err[:, np.any(pats != pats[:, :1, :], axis=(1, 2))] += 100000
        color, index = np.unravel_index(err.argmin(), err.shape)
        nums[j], attrs[j] = ids[index], slots[color] + banks[index]
    # Rail and latch bands are applied only to complete shutter tiles.
    # Partial tiles keep the silhouettes at the sides of the doorway.
    door = np.flatnonzero(np.all(originals == DOOR, axis=1))
    if len(door):
        for y, j in [(3, 17), (6, 16), (12, 17)]:
            section = int(np.searchsorted(np.cumsum(HEIGHTS), y, side="right"))
            row = y - sum(HEIGHTS[:section])
            band = dictionary[section][row]
            band[band == door[0]] = 238 + j
            nums[238 + j], attrs[238 + j] = 110 + j, 8 + pal[j]
    return nums, attrs, np.frombuffer(b"".join(map(encode, artwork())), dtype="u1")


def profiles(cells, chosen, first, last):
    part = cells[:, first:last].copy()
    rows, idx, freq = np.unique(part, axis=0, return_inverse=True, return_counts=True)
    sel, assignment = minimize(chosen[rows].reshape(len(rows), -1), freq, 256)
    book = np.zeros((last - first, 256), dtype="u1")
    book[: last - first, : len(sel)] = rows[sel].T
    return book, assignment[idx.ravel()]


def bake(n):
    data = np.load(RAYFILE)
    p, ii, f, idx = tiles(data, n)
    used, remap = minimize(p, f, 254)
    originals = p[used]
    cells = remap[ii].reshape(-1, 14)
    dictionary = []
    keys = []
    first = 0
    for height in HEIGHTS:
        last = first + height
        book, k = profiles(cells, originals, first, last)
        dictionary.append(book)
        keys.append(k)
        first = last
    decoded = np.column_stack(
        [b[:height, k].T for b, k, height in zip(dictionary, keys, HEIGHTS)]
    )
    want = p[ii].reshape(-1, 14, 16)
    got = originals[decoded]
    print(
        "material disagreement",
        np.mean(want != got),
        "boundary group",
        np.mean(GROUP[want] != GROUP[got]),
        flush=True,
    )
    nums, attrs, atlas = match(originals, dictionary)
    # Two independent 4-pixel depth samples, even on the cheapest test.
    az = np.arange(BEARINGS) * (512 // BEARINGS)
    center = data["depth"]
    depth = center[:, (az[:, None] + [-2, 2]) % 512, 0].reshape(-1, 2)
    cap, foot, lip = [data[name][:, az, 0].ravel() for name in ("cap", "foot", "lip")]
    clips = np.where(foot == 0, 0, cap + ((foot >= 128) * 128)).astype("u1")
    geometry = np.column_stack([depth, clips, lip])
    if DENSE:
        packed, codes = depths(geometry)
        geom = [codes]
    else:
        packed = np.empty((0, 256), dtype="u1")
        geom = list(geometry.T)
    streams = np.column_stack([*keys, *geom]).astype("u1").reshape(-1, 1024)
    np.savez(
        OUT / f"{PREFIX}{n}.npz",
        data=streams,
        nums=nums,
        atlas=atlas,
        attrs=attrs,
        book=np.vstack(dictionary),
        packed=packed,
    )


def depths(geometry):
    # Keep the two wall depths and the lower clip correlated. Never trade a
    # missing edge for an active clip or move an edge across the eye plane.
    u, rev, f = np.unique(geometry, axis=0, return_inverse=True, return_counts=True)
    z = u.astype("i4")
    group = (z[:, 2] != 0) + (z[:, 2] >> 7)
    # A clip above the horizon can obscure an entire elevated actor.
    w = f**0.28 * np.where((z[:, 2] >= 128) & (z[:, 2] < 184), 1.5, 1)
    best = np.full(len(f), 10**7)
    codes = np.zeros(len(f), dtype="u1")
    packed = np.zeros((256, 4), dtype="u1")
    for j in range(min(256, len(f))):
        i = np.argmax(w * best)
        packed[j] = u[i]
        a, b, c, d = np.abs(z - z[i]).T
        err = 2 * (a + b) + 6 * c + d + (group != group[i]) * 100000
        codes[err < best] = j
        np.minimum(err, best, out=best)
    # Fit centers to the common surfaces too. Pure farthest-point seeding
    # spends too many words on isolated corners, which can put an ordinary
    # wall in front of an actor on the same visible platform.
    for _ in range(6):
        for k in range(4):
            sums = np.bincount(codes, weights=f * z[:, k], minlength=256)
            counts = np.bincount(codes, weights=f, minlength=256)
            occupied = counts > 0
            packed[occupied, k] = np.rint(sums[occupied] / counts[occupied])
        best.fill(10**7)
        for j, (_, _, cc, _) in enumerate(packed.astype("i4")):
            a, b, c, d = np.abs(z - packed[j]).T
            g = int(cc != 0) + int(cc >> 7)
            err = 3 * (a + b) + 6 * c + d + (group != g) * 100000
            codes[err < best] = j
            np.minimum(err, best, out=best)
    codes = codes[rev.ravel()]
    got = packed[codes].astype("i4")
    delta = np.abs(got - geometry)
    sel = geometry[:, 2] != 0
    assert np.array_equal(sel, got[:, 2] != 0)
    assert np.array_equal(geometry[:, 2] >> 7, got[:, 2] >> 7)
    print(
        "wall depth errors in units",
        np.percentile(delta[:, :2] * 4, [50, 95, 100]),
        "clip errors in px",
        np.percentile(delta[sel, 2], [50, 95, 100]),
        flush=True,
    )
    return packed.T, codes


if __name__ == "__main__":
    import sys

    for n in sys.argv[1:] or [40, 80, 20]:
        bake(int(n))
