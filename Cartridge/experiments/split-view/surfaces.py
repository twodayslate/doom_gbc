"""Original plane and wall finishes for the dense renderer. Run with DENSE=1."""

import numpy as np
from project import (
    OUT,
    DENSE,
    FLOOR,
    CEIL,
    STEEL,
    SIDE,
    WOOD,
    POST,
    ALLOY,
    STEP,
    OVER,
    POOL,
    TOXIC,
    PATH,
    DOOR,
    LAMP,
    CONSOLE,
    SHADOW,
)
import dictionary as lib
from cart import build
from scene import raw, m

NAME = "densePaint"
X, Y = 32, 64


def artwork():
    # Paired raking-light seams. Keep glare inside the joint so distant
    # surfaces retain a single quiet value between the larger forms.
    def slab(diagonal):
        tile = np.ones((8, 8), dtype="u1")
        tile[5, 6] = 1 if diagonal else 2
        if diagonal is not None:
            for y in range(8):
                for x in range(8):
                    if diagonal(y, x):
                        tile[y, x] = 0
        return tile

    def t(lines):
        return lib.pattern(*lines.split())

    return [
        slab(None),
        slab(lambda y, x: x == y),
        slab(lambda y, x: x == y // 2),
        slab(lambda y, x: x == 4 + y // 2),
        slab(lambda y, x: y == x // 2),
        slab(lambda y, x: y == x // 2 + 4),
        # 116, 117. A keyed floor plate and a channel with a lit edge.
        t("00000000 11111111 11111111 11111111 11111111 11111111 11111121 11111111"),
        t("00000000 22222222 11111111 12111121 11111111 11111111 11111111 00000000"),
        # 118, 119. Fluted support and satin cladding.
        t("01211100 01211100 01210100 01211100 01211100 01211100 01210100 01211100"),
        t("11111210 11111210 11111210 11111210 11111210 11111210 11111210 11111210"),
        # 120, 121. Recessed conduit and vent slots.
        t("00000000 01000010 00000000 11111111 00000000 00000000 01000010 00000000"),
        t("00100000 00100010 00100000 00100000 00100000 00000000 00100000 00100000"),
        # 122, 123. Recesses, small activity lamps.
        t("00000000 00000000 01000000 00000000 00000000 00000000 00000010 00000000"),
        t("00000000 00111100 00000000 03100010 00000000 01100110 00000000 00000000"),
        # 124, 125. Ripple and mottled aggregate.
        t("11111111 11111111 10111111 11110011 11111111 11111111 11111111 21111111"),
        t("11110111 11111111 11111111 11111111 11111111 11111011 11111111 11111111"),
        # 126, 127. Latch and stair nose.
        t("00000000 33330000 33300003 33000033 30000333 00003333 00000000 11111111"),
        t("22222222 11111111 11011111 11111111 11111111 11111101 11111111 00000000"),
    ]


def tile(i, p, flags=0):
    return (i, 8 | p | flags)


def solid(tone, p):
    return ([1, 0, 149, 148][tone], p)


def make():
    assert DENSE, "Run with DENSE=1 after building dense80"
    base = dict(np.load(OUT / "dense80.npz"))
    original_depths = base["data"].reshape(-1, 4)[:, 3].copy()
    # Reconstruct the semantics for each entry in the baseline dictionary.
    rays = np.load(OUT / "dense.npz")
    p, _, freq, _ = lib.tiles(rays, 80)
    used, _ = lib.minimize(p, freq, 254)
    materials = np.empty((256, 4, 4), "u1")
    materials[:254] = p[used].reshape(-1, 4, 4)
    materials[254:] = DOOR
    direct = {}
    strips = {}
    ids = np.zeros(256, "u1")
    flags = np.zeros(256, "u1")

    def single(pair):
        if pair not in direct:
            i = len(direct)
            assert i < 128
            direct[pair] = i
            ids[i], flags[i] = pair
        return direct[pair]

    def strip(*pairs):
        if len(set(pairs)) == 1:
            return single(pairs[0])
        if pairs not in strips:
            i = 128 + 4 * len(strips)
            assert i <= 252, (i, pairs)
            strips[pairs] = i
            for j, pair in enumerate(pairs):
                ids[i + j], flags[i + j] = pair
        return strips[pairs]

    # The radial seams meet at a single vanishing point. Floor and
    # ceiling use the opposite vertical orientation of the same six tiles.
    planes = np.zeros((2, 256), "u1")
    for y in range(14):
        for x in range(20):
            dx = max(x - 10, 9 - x)
            dy = max(y - 7, 6 - y)
            flip = (X if x < 10 else 0) | (Y if y < 7 else 0)
            if dx == dy:
                i = 111
            elif dx == dy // 2:
                i = 112 + (dy % 2)
            elif dx // 2 == dy:
                i = 114 + (dx % 2)
            else:
                i = 116 if dy in (2, 5) else 110
            planes[y // 8, (y % 8) * 32 + x] = single(tile(i, 5, flip))

    def wall(mat, y):
        def t(k, f=0):
            return tile(k, 2, f)

        def u(k, f=0):
            return tile(k, 5, f)

        def warm(k, f=0):
            return tile(k, 1, f)

        def green(k, f=0):
            return tile(k, 0, f)

        def blue(k, f=0):
            return tile(k, 3, f)

        if (mat == FLOOR and y >= 8) or (mat == CEIL and y <= 6):
            return 255
        if mat in (FLOOR, CEIL):
            return single(solid(0, 2))
        if mat == OVER:
            return single(solid(0, 5))
        if mat == DOOR:
            if y == 6:
                return strip(warm(126), warm(126), warm(126), warm(120))
            if y in (3, 12):
                return strip(t(83), t(83), t(103), t(83))
            if y in (2, 10):
                return strip(t(87), t(92), t(103), t(92))
            return strip(t(86), t(92), t(90), t(92))
        if mat == LAMP:
            return single(t(71))
        if mat == STEP:
            return single(warm(127))
        if mat == WOOD:
            return strip(warm(125), warm(110), warm(125, Y), warm(110))
        if mat == POST:
            return single(warm(118))
        if mat == ALLOY:
            if y in (4, 7, 10):
                return strip(t(117), t(117), t(117), t(119))
            return strip(t(118), t(110), t(110, X), t(119))
        if mat == STEEL:
            if y in (5, 9):
                return single(u(116))
            return strip(u(118), u(125), u(125, X), u(119))
        if mat == SIDE:
            if y in (4, 8, 11):
                return single(t(120))
            return strip(u(121), u(122), u(122, X), u(121, X))
        if mat == SHADOW:
            if y in (3, 8):
                return strip(green(120), green(120), green(120), green(121))
            return strip(green(121), green(122), green(121), green(118))
        if mat == CONSOLE:
            if y in (3, 7, 11):
                return strip(blue(120), blue(123), blue(120), u(120))
            return strip(blue(123), blue(124), blue(122), u(118))
        if mat == POOL:
            return strip(blue(125), blue(125, Y), blue(125, X), blue(125, X | Y))
        if mat == TOXIC:
            return strip(green(90), green(85, Y), green(90, X), green(90, Y))
        if mat == PATH:
            if y == 12:
                return single(warm(125))
            return strip(warm(125), warm(110), warm(110, X), warm(125, X))
        raise ValueError(mat)

    def edge(k, y, a, mat):
        n = np.count_nonzero(a == STEP)
        if n >= 3:
            row = np.argmax((a == STEP).sum(1))
            if row == 0:
                return single(tile(127, 1))
            # A dark seam survives the jump from tile to tile. Repeated
            # bright highlights otherwise break into dashes on the rim.
            return single((52 + row * 2, 1))
        if POOL in a and SIDE in a:
            # A low water lip uses a continuous contour. Sample its
            # y coordinate from the boundary rather than the wall image.
            p = (a == POOL).sum(axis=1) >= 2
            if p.any() and not p.all():
                if p[0] and p[-1]:
                    return single((196, 3))
                if p[0] and not p[-1]:
                    return single((192 + 2 * int(p.sum()), 3))
                elif p[-1] and not p[0]:
                    return single((192 + 2 * int(p.sum()), 3 | Y))
        if POOL in a and CONSOLE in a:
            return single(tile(124, 3))
        if POOL in a and FLOOR in a:
            return single((6, 3))
        if TOXIC in a and mat == TOXIC:
            return single(tile(90, 0))
        if PATH in a and mat == PATH:
            # A small patch of walkway should not turn the entire tile
            # into a flat wall. Keep the edge on the correct side.
            rows = (a == PATH).sum(axis=1) >= 2
            if rows[0] and not rows[-1]:
                return single((224 + 8 - 2 * int(rows.sum()), 1 | Y))
        if (POST in a or WOOD in a) and np.all(a == a[0]):
            return single(tile(118, 1))
        if FLOOR in a and (SIDE in a or ALLOY in a):
            if ((a == FLOOR).sum(1) >= 2).any() and np.all(a[-1] == FLOOR):
                q = int(((a == FLOOR).sum(1) >= 2).sum())
                if q < 4:
                    return single((224 + 8 - 2 * q, 5))

        key = (int(base["nums"][k]), int(base["attrs"][k]))
        if not key[1] & 8:
            return single(key)
        # An old mixed cell can still select a homogeneous base pattern.
        # Never use its old tile number after replacing the artwork.
        if key[0] in (110, 111, 118):
            return single(solid(0, key[1] & 7))
        if key[0] in (112, 113):
            return single(tile(120, key[1] & 7))
        if key[0] in (114, 116, 121):
            return single(tile(125, key[1] & 7))
        if key[0] == 115:
            return single(tile(118, key[1] & 7))
        if key[0] == 117:
            return single(tile(127, 1))
        if key[0] == 119:
            return single(tile(124, 3))
        if key[0] == 124:
            return single(tile(123, 3))
        if key[0] == 125:
            return single(tile(121, key[1] & 7))
        if key[0] == 122:
            return single(tile(90, 2))
        if key[0] == 123:
            return single(tile(71, 2))
        return wall(mat, y)

    book = base["book"].copy()
    for y, row in enumerate(book):
        for j, k in enumerate(row):
            a = materials[k]
            mat = np.argmax(np.bincount(a.ravel()))
            if np.all(a == mat):
                row[j] = wall(mat, y)
            else:
                row[j] = edge(k, y, a, mat)
    # Reuse duplicate span slots to carry room lighting and distance.
    # A column can use a more specific version only when its silhouette
    # survives unchanged. No actor coordinate or camera direction tests.
    positions = rays["poses"]
    records = base["data"].reshape(len(positions), 64, 4)
    z = base["packed"][0, records[:, :, 3]].astype(int) * 4
    moss = np.array([m.sectors[i][3].startswith(b"FLOOR7") for i in positions[:, 2]])[
        :, None
    ]
    upper = strip(tile(125, 0), tile(110, 0), tile(125, 0, X), tile(110, 0, Y))
    rib = single(tile(116, 0))
    lit = strip(tile(118, 2), tile(110, 2), tile(125, 2), tile(110, 2, X))
    hazy = strip(tile(119, 5), tile(125, 5), tile(110, 5, X), tile(118, 1))
    console = strip(tile(123, 3), tile(124, 3), tile(123, 3, X), tile(118, 5))
    olive = strip(tile(119, 0), tile(125, 0), tile(125, 0, X), tile(119, 0, X))
    for part, (start, end) in enumerate(((0, 5), (5, 9), (9, 14))):
        table = book[start:end]
        _, ix, inv = np.unique(table, axis=1, return_index=True, return_inverse=True)
        spare = sorted(set(range(256)) - set(ix))
        alias = ix[inv.ravel()]
        labels = records[:, :, part]
        labels[:] = alias[labels]
        original = labels.copy()
        candidates = []
        for key in ix:
            span = table[:, key]
            choices = []
            if part == 0 and (span == 255).any():
                choices.append(
                    (
                        moss,
                        np.where(span == 255, [upper, upper, upper, rib, upper], span),
                    )
                )
            near = span.copy()
            far = span.copy()
            for j, c in enumerate(span):
                mat = materials[base["book"][start + j, key]]
                if not np.all(mat == mat[0, 0]):
                    continue
                kind = mat[0, 0]
                if kind == ALLOY and c != wall(ALLOY, 4):
                    near[j] = lit
                    far[j] = hazy
                if kind == CONSOLE and start + j not in (3, 7, 11):
                    near[j] = console
                if kind == SHADOW and start + j not in (3, 8):
                    near[j] = olive
            choices.extend([(z < 210, near), (z > 360, far)])
            for eligible, new in choices:
                if np.array_equal(span, new):
                    continue
                keep = (original == key) & eligible
                if keep.any():
                    candidates.append((keep.sum(), key, eligible, new))
        for (_, key, eligible, new), dest in zip(
            sorted(candidates, key=lambda h: -h[0]), spare
        ):
            table[:, dest] = new
            labels[(original == key) & eligible] = dest
        print(part, len(spare), "free codes,", len(candidates), "lighting variants")
    assert np.array_equal(original_depths, base["data"].reshape(-1, 4)[:, 3])
    print(len(direct), "static finishes", len(strips), "strips", flush=True)
    # Lower contrast of the structural inks. Leave object palettes alone.
    ink = np.frombuffer(raw[0x3AEA00:0x3AEA28], dtype="<u2").copy().reshape(5, 4)

    def rgb(r, g, b):
        return r + (g << 5) + (b << 10)

    ink[0] = [rgb(2, 3, 2), rgb(5, 6, 4), rgb(5, 10, 1), rgb(8, 14, 2)]
    ink[2] = [rgb(3, 3, 3), rgb(9, 9, 8), rgb(14, 14, 13), rgb(26, 26, 25)]
    ink[3] = [rgb(0, 0, 3), rgb(0, 0, 8), rgb(9, 6, 4), rgb(3, 6, 20)]
    ink[4] = [rgb(2, 2, 2), rgb(4, 4, 4), rgb(6, 6, 6), rgb(12, 12, 11)]
    base.update(
        ink=ink,
        book=book,
        nums=ids,
        attrs=flags,
        planes=planes,
        atlas=np.frombuffer(b"".join(map(lib.encode, artwork())), dtype="u1"),
    )
    np.savez(OUT / (NAME + ".npz"), **base)
    build(80, NAME)


if __name__ == "__main__":
    make()
