"""Four panoramas per grid cell. The isolated Fast Play-only ROM reassigns
the 40 data banks owned by v84's detailed-mode opaque wall refinement."""

import struct
import numpy as np
from geometry import OUT, poses, trace
from scene import raw, sym
from opaque_cells import DATA_BANKS
import compile_views as link
import re


def bake():
    pos = []
    for _, (x, y, s) in poses().items():
        for dy in (-4, 4):
            for dx in (-4, 4):
                pos.append((x + dx, y + dy, s))
    a, z, f, l, d = trace(pos)
    np.savez(OUT / "dense.npz", buf=a, z=z, ft=f, lp=l, ld=d, poses=pos)


def lock(img):
    assert len(DATA_BANKS) == 40
    assert all(
        "opaque_cell" in k for k, a in sym.items() if k.startswith("_") and a >> 16 in DATA_BANKS
    )
    levels = (sym["_levels"] >> 16) * 16384 + sym["_levels"] % 16384
    for i in range(9):
        for j in range(32):
            b, p = struct.unpack_from("<BH", raw, levels + 130 * i + 34 + 3 * j)
            assert b + 256 * (p >> 15) not in DATA_BANKS
    start = 237 * 16384
    # Disable cycle_view and force Fast Play for B + Start shortcuts.
    assert img[start + 0x2A5A : start + 0x2A60] == bytes.fromhex("fa ff c2 3d 20 07")
    img[start + 0x2A5A] = 0xC9
    shortcuts = [
        x.start()
        for x in re.finditer(b"\x21\xff\xc2\x36\x02", raw[start : start + 16384])
        if x.start() > 0x2A9A
    ]
    assert len(shortcuts) == 2, shortcuts
    for i in shortcuts:
        img[start + i + 4] = 5
    for b in DATA_BANKS:
        img[16384 * b : 16384 * (b + 1)] = b"\xff" * 16384


def locations():
    slots = [(b, i) for b in DATA_BANKS for i in range(0x4000, 0x8000, 512)]
    for b, lo, _ in link.free_banks():
        if b not in DATA_BANKS:
            slots.extend((b, p) for p in range((lo + 511) & ~511, 0x8000, 512))
    return slots


def code(src):
    # Record order is upper left, upper right, lower left, lower right.
    return src.replace(
        "        ld a,(hl)\n        rrca",
        """        ld a,(#0xc182)
        and #8
        rrca
        ld d,a
        ld a,(#0xc184)
        and #8
        or d
        rrca
        rrca
        or (hl)
        rrca""",
    )


if __name__ == "__main__":
    lock(bytearray(raw))
    print("slots", len(locations()), flush=True)
    bake()
