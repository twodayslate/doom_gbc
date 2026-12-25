"""Fit 80 angular samples in each 128-byte location record."""

import numpy as np


def pack(ids, depth, patterns):
    # Group profiles by their typical range. Each group has 16 representative
    # distances. Neighboring angular samples therefore fit in three bytes.
    z = np.rint(depth / 4).clip(1, 255).astype("i")
    med = np.array([np.median(z[ids == k]) for k in range(256)])
    order = np.argsort(med, kind="stable")
    codes = np.argsort(order).astype("u1")[ids]
    table = np.zeros(256, "u1")
    quant = np.zeros_like(codes)
    for group in range(16):
        mask = (codes >> 4) == group
        vals = z[mask]
        hist = np.bincount(vals, minlength=256).astype(float)
        xs = np.arange(256)
        # Partition the range distribution into 16 bins, minimizing squared
        # error subject to an absolute radius of eight range units per bin.
        # Include rare samples in the bound even if they occur just once.
        x = np.flatnonzero(hist)
        lo = x[:, None]
        hi = x[None, :]

        def sums(values):
            c = np.r_[0, np.cumsum(values)]
            return c[None, 1:] - c[:-1, None]

        w = hist[x]
        wx = sums(w * x)
        wt = sums(w)
        center = np.clip(np.rint(wx / np.maximum(wt, 1)), hi - 8, lo + 8)
        cost = sums(w * x * x) - 2 * wx * center + wt * center * center
        cost[(hi - lo > 16) | (hi < lo)] = np.inf
        total = np.r_[0, np.full(len(x), np.inf)]
        choices = []
        for _ in range(min(16, len(x))):
            paths = total[:-1, None] + cost
            choices.append(paths.argmin(0))
            total = np.r_[np.inf, paths.min(0)]
        assert np.isfinite(total[-1])
        values = np.ones(16, int)
        end = len(x) - 1
        for i in reversed(range(len(choices))):
            start = choices[i][end]
            values[i] = center[start, end]
            end = start - 1
        table[group * 16 : group * 16 + 16] = values
        quant[mask] = np.argmin(abs(xs[:, None] - values), axis=1)[vals]
    actual = table[(codes & 240) | quant]
    assert abs(actual - z).max() <= 8
    print(
        "Wall range error in world units, median / p95 / max",
        np.percentile(abs(actual - z) * 4, [50, 95, 100]),
        flush=True,
    )
    packed = np.zeros((len(z) // 80, 128), "u1")
    packed[:, :120] = np.column_stack(
        [codes[::2], quant[::2] | (quant[1::2] << 4), codes[1::2]]
    ).reshape(-1, 120)
    return (
        packed.reshape(-1, 512),
        table,
        np.frombuffer(patterns, "u1").reshape(256, 16)[order].copy(),
        order,
    )


def start(src):
    # The 20 visible tiles span 90 degrees. Split 5*yaw into an angular
    # record number and a 0..7 pixel horizontal phase.
    a = src.index("        ; Center a 20-column")
    b = src.index("        or l", a)
    src = (
        src[:a]
        + """
        push hl
        ld a,(#0xc197)
        ld e,a
        ld d,#0
        ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        add hl,de
        ld a,l
        rrca
        and #7
        ldh (#0x4b),a
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        pop hl
        sub #10
        jr nc,01887$
        add #80
01887$:
"""
        + src[b:]
    )
    a = src.index("        ld a,(#0xc197)", src.index("01885$:"))
    b = src.index("        ldh a,(#0xff)", a)
    return src[:a] + src[b:]


def columns(src):
    # Keep the existing perspective correction in the center. The two
    # outermost rays now point 42.75 and 38.25 degrees off center.
    old = "    ld b,(hl)\n    inc hl"
    assert old in src
    src = src.replace(
        old,
        """    push bc
    ld c,(hl)
    ld b,#0x5b
    push af
    ld a,(bc)
    ld b,a
    pop af
    pop de
    ld c,e
    inc hl""",
    )
    a = src.index("    cp #7")
    b = src.index("01002$:", a)
    return (
        src[:a]
        + """    cp #6
    jr nc,01004$
    cp #2
    jr nc,01002$
    jr 01003$
"""
        + src[b:]
    )
