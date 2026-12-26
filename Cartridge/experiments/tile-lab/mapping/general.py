"""Fit alternative shared-material lookups from the previous live route.
The 123 PC test images never enter the table generator."""

import numpy as np
from capture90 import ROM, WAD, OUT, Mission, Wad, capture
from score import difference
from capture90 import original_cells
from native import read, pixels
from shared import SLOTS, NATIVE_COLORS
from encode import picture, variants


def decode(src):
    key = (src[:, 1] & 15).astype("i4")
    key -= 2 * (key >= 8)
    return key * 256 + src[:, 0], ((src[:, 1] >> 5) & 3).astype("i4")


def context(src, kind):
    key, flip = decode(src)
    y = np.arange(14)[None, :, None]
    sides = np.pad(key, ((0, 0), (1, 1), (1, 1)), mode="edge")
    x = (sides[:, 1:-1, :-2] != key) * 1 + 2 * (sides[:, 1:-1, 2:] != key)
    z = (sides[:, :-2, 1:-1] != key) * 1 + 2 * (sides[:, 2:, 1:-1] != key)
    if kind == "base":
        return key * 0
    if kind == "height":
        return np.broadcast_to(((y >= 4) + (y >= 7) * 1 + (y >= 10) * 1), key.shape)
    if kind == "neighbours":
        return x + 4 * z
    raise KeyError(kind)


def score(rgb):
    d = difference(rgb, n["pc"])
    return np.round(
        [
            100 * (d <= 2).mean(),
            100 * (d[n["edges"]] <= 2).mean(),
            100 * (difference(rgb, h["lcd"]) <= 2).mean(),
            np.abs(rgb.astype("f") - n["pc"]).mean(),
        ],
        3,
    )


def index_from_lut(lut):
    ids = np.zeros((2, 256), "i4")
    for idx, (bank, i) in enumerate(SLOTS):
        ids[bank >> 3, i] = idx
    x, a = lut
    slot = np.zeros(8, "i4")
    slot[NATIVE_COLORS] = np.arange(5)
    return ids[(a & 8) >> 3, x] + ((a >> 5) & 3).astype("i4") * 240 + 960 * slot[a & 7]


def table(ids):
    banks, nums = np.array(SLOTS, "u1").T
    j = ids % 240
    return np.array(
        [nums[j], banks[j] | NATIVE_COLORS[ids // 960] | (ids // 240 % 4) * 32], "u1"
    )


def display(pred):
    code = pred.reshape(-1, 280)
    return picture(lib[n["poses"][:, -1, None], code])


def fit(kind):
    c = context(train, kind).ravel()
    code = k + c * 3072
    ix, rev, count = np.unique(code[valid], return_inverse=True, return_counts=True)
    # Canonicalize the orientation before averaging samples. Use the
    # actual ratio of sector brightness variants for each table entry.
    target = np.zeros((len(ix), 192), "f")
    sel = labels[valid]
    for a in range(0, len(sel), 8192):
        s = slice(a, a + 8192)
        np.add.at(target, rev[s], lib[0, sel[s]].reshape(-1, 192))
    weights = np.zeros((len(ix), 3), "f")
    np.add.at(weights, (rev, light[valid]), 1)
    # Include the v90 choice as a weak prior to avoid overfitting rare materials.
    prior = orig[ix % 3072]
    baseline = lib[0, prior].reshape(-1, 192)
    mean = target / count[:, None]
    old = baseline.reshape(-1, 64, 3)
    # Preserve most contrast within a tile while fitting its color.
    target = mean + 0.65 * (old.astype("f") - old.mean(1, keepdims=True)).reshape(
        -1, 192
    )
    t = (target + baseline * 0.2) / 1.2
    used = count >= 20
    chosen = prior.copy()
    for a in range(0, len(ix), 128):
        s = slice(a, a + 128)
        err = np.zeros((len(t[s]), 4800), "f")
        for i in range(3):
            f = lib[i].reshape(-1, 192).astype("f")
            err += (np.einsum("ij,ij->i", f, f) - 2 * t[s].astype("f") @ f.T) * weights[
                s, i, None
            ]
        err[:, bad] = np.inf
        chosen[s] = err.argmin(1)
    chosen[~used] = prior[~used]
    out = orig.copy()
    if kind == "base":
        out[ix] = chosen
        buf = bytearray(ROM.read_bytes())
        pos = buf.index(lut.tobytes())
        buf[pos : pos + 6144] = table(out).tobytes()
        buf[334:336] = bytes(2)
        buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
        rgb = display(noflip(out[nk], nf))
        np.save(OUT / "refit.npy", rgb)
        game = capture(data=bytes(buf))
        assert np.array_equal(game["lcd"], rgb)
        print(
            "same size, native checked",
            score(rgb),
            "changed",
            (out != orig).sum(),
            flush=True,
        )
        return out
    full = np.tile(fitted, (int(c.max() + 1), 1)).ravel()
    full[ix[used]] = chosen[used]
    query = nk + context(n["src"], kind) * 3072
    pred = noflip(full[query], nf)
    rgb = display(pred)
    np.save(OUT / (kind + ".npy"), rgb)
    print(
        kind, len(full) * 2, "dense bytes", used.sum(), "keys", score(rgb), flush=True
    )


def noflip(ids, f):
    return (ids // 960) * 960 + (((ids // 240) % 4) ^ f) * 240 + ids % 240


if __name__ == "__main__":
    n, h = [np.load(OUT / (x + ".npz")) for x in ("native", "live")]
    data = ROM.read_bytes()
    level = Mission(data, Wad(WAD), 1)
    lut = original_cells(data)
    orig = index_from_lut(lut)
    tt = read("shared_atlas.inc", "shared_atlas")
    palettes = tt[3840:].view("<u2").reshape(5, 4)
    col = (palettes[:, :, None] >> [0, 5, 10]) & 31
    ramps = np.repeat(col[None], 3, axis=0)
    ramps[1:, 0] = [
        [[5, 5, 4], [10, 10, 9], [13, 14, 12], [19, 20, 17]],
        [[2, 2, 2], [5, 5, 5], [9, 9, 8], [14, 14, 12]],
    ]
    pat = variants(pixels(tt[:3840]))
    bad = np.r_[np.zeros(3840, bool), (pat == 3).any(1)]
    lib = (ramps[:, :, pat, :] * 8).astype("u1").reshape(3, 4800, 64, 3)
    nk, nf = decode(n["src"])
    rgb = display(noflip(orig[nk], nf))
    print(
        "baseline",
        score(rgb),
        "assisted",
        score(h["lcd"]),
        np.count_nonzero(rgb != n["lcd"]),
    )
    assert np.array_equal(rgb, n["lcd"])
    print("21-view cache", score(np.load(OUT / "probe.npz")["lcd"]))
    source = np.load(OUT / "train.npz")
    poses = source["poses"]
    test = set(map(tuple, n["poses"][:, :3]))
    mask = np.array([tuple(i[:3]) not in test for i in poses])
    train = source["src"][mask]
    maps = source["maps"][mask]
    assert len(maps) == len(train)
    k, fl = decode(train)
    light = np.repeat(
        [[0, 0, 2, 1][level.native[z][7] & 3] for z in poses[mask, 3]], 280
    )
    valid = ((train[:, 1] & 7) != 4).ravel()
    labels = (
        maps[:, 0].astype("i4")
        + ((maps[:, 1] >> 5) ^ fl) * 240
        + (maps[:, 1].astype("i4") & 7) * 960
    ).ravel()
    k = k.ravel()
    print("training frames", len(train), flush=True)
    fitted = fit("base")
    for name in ["height", "neighbours"]:
        fit(name)
