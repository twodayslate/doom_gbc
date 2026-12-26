"""Compile view-dependent 8x8 wall patterns from the project's procedural materials.

The fit uses the material functions, camera optics and cartridge palettes only.
A wall cell keeps a resident fallback even when a transient pattern wins.
"""

from dataclasses import dataclass

import numpy as np
from compile_relay import PAGE, ZS, projected
from native import pixels
from encode import variants
from shared import SLOTS, NATIVE_COLORS
from studio import stock

# Material-specific strip budgets. Keep separate X and Y illumination.
COUNTS = (14, 13, 9, 21, 10, 34, 12, 15)
PALETTES = ((5, 2), (2, 5), (0,), (3, 5), (5,), (1, 2), (1,), (5, 2))


def planar(material, side, art):
    """Integrate two samples per axis in screen space before the palette fit."""
    z = ZS[:, None, None, None]
    rgb = projected(art, material, side)
    if material == 0:
        # This ramp gets a second light pass when the sector palette loads.
        return rgb * (0.76 + 0.22 * (z[..., None, None] > 220))
    if material == 7:
        return rgb * 1.37
    if material not in (1, 3, 5):
        return rgb
    x = (np.arange(16)[None, None, None, :] + 0.5) * 0.5 - 4
    u = 2 + np.arange(16)[None, :, None, None] * 4 + x * z / 80
    v = 87 + ((np.arange(224)[None, None, :, None] + 0.5) * 0.5 - 56) * z / (
        160 * 112 / 168
    )

    # Horizontal joints and vertical dividers in world coordinates. A narrow
    # reflected edge on one side gives the seams a consistent light direction.
    def seam(q, w, bevel):
        t = q % w
        return np.where(t < bevel, 0.52, np.where(t < 1.7 * bevel, 1.17, 1.0))

    def integrate(surface):
        return surface.reshape(16, 16, 14, 8, 2, 8, 2, 3).mean((4, 6)).clip(0, 248)

    if material == 1:
        if side:
            shade = seam(u, 32, 2.6) * seam(u, 8, 1.1) * seam(v, 64, 3.5)
        else:
            shade = seam(u, 32, 2) * seam(v, 12, 2.5)
        gain = (1.05 if not side else 0.70) * (0.58 + 0.42 / (1 + 0.004 * z))
        return integrate((shade * gain)[..., None] * np.array([214, 214, 211]))
    if material == 3:
        # Vertical equipment bays. A single palette serves both the
        # blue screens and their uprights, reserving ink 3 for the HUD.
        rim = (u % 32 < 8) | (v % 64 < 4)
        screen = np.where((u % 32 < 13)[..., None], [13, 19, 78], [7, 7, 38])
        panel = np.where(rim[..., None], [46, 46, 54], screen)
        return integrate(panel) * 0.87 + rgb * 0.13

    # Steel panels. Keep the ribs coherent across all fourteen rows,
    # preserving a warm strip of the stock finish every 64 world units.
    rib = (u % 64) < 17
    color = np.where(rib[..., None], [135, 137, 137], [133, 108, 84])
    shade = seam(u, 32, 1.75) * seam(v + 5, 32, 2)
    shade *= np.where((v + 5) % 32 > 29, 0.69, 1)
    shade *= np.where(rib, seam(u, 8, 1), 0.98 + 0.085 * np.cos((u - 23) * np.pi / 16))
    gain = (1.10 if not side else 0.99) * (0.39 + 0.61 / (1 + 0.003 * z))
    steel = integrate((shade * gain)[..., None] * color)
    panel = 0.8 * steel + 0.2 * rgb
    grey = panel.mean(-1, keepdims=True)
    out = grey * 0.95 + (panel - grey) * 0.12
    out[:, 4:6] = rgb[:, 4:6] * 1.03
    return out


def distances(a, b):
    a = np.ascontiguousarray(a, dtype="f")
    b = np.ascontiguousarray(b, dtype="f")
    return (a * a).sum(1)[:, None] + (b * b).sum(1)[None, :] - 2 * (a @ b.T)


def select(dist, count, weights):
    """Greedy weighted k-medoids. Each result is a complete, coherent post."""
    best = np.full(len(weights), np.inf)
    ids = []
    for _ in range(count):
        cost = np.minimum(dist, best) @ weights
        cost[ids] = np.inf
        k = cost.argmin()
        ids.append(k)
        best = np.minimum(best, dist[k])
    return np.array(ids), dist[ids].argmin(0)


def projected_strips(original=False):
    art = stock()
    weights = np.repeat(np.array([1, 1, 2, 2, 3, 3, 4, 4, 4, 4, 4, 3, 2, 2, 1, 1]), 16)
    source = []
    selectors = []
    owners = []
    for k, budget in enumerate(COUNTS):
        for side in range(2):
            pic = projected(art, k, side) if original else planar(k, side, art)
            # Work in half-resolution RGB features with integer values.
            strips = pic.reshape(256, 14, 8, 8, 3)
            feature = strips.reshape(256, 14, 4, 2, 4, 2, 3).mean((3, 5))
            feature = np.rint(feature / 4).reshape(256, -1)
            ids, index = select(distances(feature, feature), budget, weights)
            selectors.extend(index + len(owners))
            owners.extend([k] * budget)
            source.append(strips[ids])
    assert len(selectors) == 4096 and len(owners) == 256
    return (
        np.array(selectors, "u1"),
        np.concatenate(source).reshape(-1, 64, 3),
        np.repeat(owners, 14),
    )


def fit(src, owners, ramps, patterns, hardware):
    result = np.zeros((len(src), 2), dtype="u1")
    error = np.full(len(src), np.inf)
    shape = variants(patterns.reshape(-1, 8, 8)).reshape(-1, 64)
    for p in NATIVE_COLORS:
        rows = np.flatnonzero([p in PALETTES[m] for m in owners])
        safe = np.flatnonzero(
            (shape.max(1) < 3) if p == 3 else np.ones(len(shape), bool)
        )
        colors = ramps[p][shape[safe]]
        d = distances(src[rows].reshape(len(rows), -1), colors.reshape(len(safe), -1))
        winner = d.argmin(1)
        err = d[np.arange(len(rows)), winner]
        use = err < error[rows]
        index = rows[use]
        flip, i = divmod(safe[winner[use]], len(patterns))
        bank, code = hardware[i].T
        result[index, 0] = code
        result[index, 1] = bank | p | (flip * 32)
        error[index] = err[use]
    return error, result


def proposals(src, owners, ramps):
    # Find the closest feasible 2bpp pattern for each projected cell.
    best = np.full(len(src), np.inf)
    ink = np.zeros((len(src), 64), "u1")
    palette = np.zeros(len(src), "u1")
    for p in NATIVE_COLORS:
        mask = np.array([p in PALETTES[m] for m in owners])
        colors = ramps[p, : 3 if p == 3 else 4]
        score = ((src[:, :, None, :] - colors) ** 2).sum(-1)
        cost = score.min(2).sum(1)
        take = mask & (cost < best)
        best[take] = cost[take]
        ink[take] = score[take].argmin(2)
        palette[take] = p
    return ink, palette, best


def pack(patterns):
    data = patterns.reshape(-1, 8, 8)
    return np.packbits(np.stack([data & 1, data >> 1], axis=2), axis=3).tobytes()


@dataclass
class Library:
    selectors: bytes
    resident: bytes
    extras: bytes
    fallback: bytes
    dynamic: bytes
    masks: bytes
    stream: bytes
    standard: bytes


def compile_tiles(rom, original=False):
    raw = np.frombuffer(rom, "u1", 3840, 498 * PAGE)
    base = pixels(raw).reshape(240, 64)
    colors = np.frombuffer(rom, "<u2", 20, 498 * PAGE + 3840).reshape(5, 4)
    ramps = np.zeros((8, 4, 3), "i4")
    ramps[NATIVE_COLORS] = ((colors[:, :, None] >> [0, 5, 10]) & 31) * 8
    selector, src, owners = projected_strips(original)
    src = np.rint(src).astype("i4")
    ink, palette, ideal = proposals(src, owners, ramps)
    old_error, standard = fit(src, owners, ramps, base, np.array(SLOTS))
    # Fit the permanent extension to recurring projected shapes. Collapse
    # reflections first so a tile never competes with its own mirror.
    refl = variants(ink.reshape(-1, 8, 8)).reshape(4, len(ink), 64)
    signature = np.packbits(np.stack((refl & 1, refl >> 1), axis=2), axis=3).reshape(
        4, len(ink), 16
    )
    keys = signature.copy().view("V16").reshape(4, len(ink))
    keys = np.sort(keys, axis=0)[0]
    _, first, group = np.unique(keys, return_index=True, return_inverse=True)
    group = group.ravel()
    rank = np.bincount(group, weights=np.maximum(0, old_error - ideal))
    chosen = first[np.argsort(-rank, kind="stable")[:29]]
    extra = ink[chosen]
    assert len(extra) == 29
    err, resident = fit(
        src,
        owners,
        ramps,
        np.vstack((base, extra)),
        np.array([*SLOTS, *[(8, i) for i in range(227, 256)]]),
    )
    # Transient tiles use an exact mask with a single hardware palette.
    # Key by fallback color and orientation too, preserving the case
    # where every transient slot has already been consumed this frame.
    lookup = np.column_stack([ink, palette, resident[:, 1]])
    _, first, group = np.unique(lookup, axis=0, return_index=True, return_inverse=True)
    rank = np.bincount(group, weights=np.maximum(0, err - ideal))
    choices = np.argsort(-rank, kind="stable")[:64]
    slots = first[choices]
    trans = resident.copy()
    for j, k in enumerate(choices):
        use = (group == k) & (err > ideal + 256)
        trans[use, 1] = 192 + j

    def table(data):
        return data.reshape(256, 14, 2).transpose(1, 2, 0).tobytes()

    return Library(
        selector.tobytes(),
        table(resident),
        pack(extra),
        resident[slots, 1].tobytes(),
        (palette[slots] | 8).tobytes(),
        pack(ink[slots]),
        table(trans),
        table(standard),
    )


def preserve(rom, selectors, table):
    """Retain the original olive and dark wall strips and compact all 8 ranges.

    The two older families use fewer strips together and keep narrow
    vertical dividers that can disappear in a new half-resolution fit.
    This selection is by material, independent of map or camera.
    """
    original = np.frombuffer(rom, "u1", 4096 + 7168, 118 * PAGE + 0x1400)
    old_index = original[:4096].reshape(8, 512)
    old_cells = original[4096:].reshape(14, 2, 256)
    new_index = np.frombuffer(selectors, "u1").reshape(8, 512)
    new_cells = np.frombuffer(table, "u1").reshape(14, 2, 256)
    index = np.zeros_like(new_index)
    cells = np.zeros_like(new_cells)
    n = 0
    for kind in range(8):
        if kind in (2, 4):
            source, posts = old_cells, old_index[kind]
        else:
            source, posts = new_cells, new_index[kind]
        lo = int(posts.min())
        end = int(posts.max()) + 1
        count = end - lo
        assert n + count <= 256
        index[kind] = posts - lo + n
        cells[:, :, n : n + count] = source[:, :, lo:end]
        n += count
    assert n == 251
    return index.tobytes() + cells.tobytes()
