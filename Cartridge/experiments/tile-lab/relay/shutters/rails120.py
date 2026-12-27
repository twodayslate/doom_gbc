"""Etched vents and anchor bolts on the live pressure panel."""

import art119
from relay119 import BASE, TAGS, RASTER, profiles

BOLT = 87, 10  # Shadow and highlight on a short slot in the existing atlas.


def select(u, v, narrow):
    x = u // 8 % (8 if narrow else 16)
    y = v // 8
    old = art119.select(u, v, narrow)
    if old == art119.INSET:
        return old if y in (3, 6) else art119.RIB
    if not narrow and x in (3, 5) and y in (3, 5, 8):
        return art119.SEAM
    return old


def apply(data):
    offsets, values, slots = profiles()
    tag = TAGS[slots[art119.INSET]]
    for page in range(0x4C00, 0x5000, 256):
        pos = BASE + page + 2 * tag
        assert data[pos : pos + 2] == bytes(art119.INSET)
        data[pos : pos + 2] = bytes(BOLT)
    start = RASTER + 0x4590
    assert data[start : start + len(values)] == values
    # Several U positions can point at the same ten-row profile.
    # Require their new materials to agree, including the narrow exit.
    changes = {}
    for i, offset in enumerate(offsets):
        for row in range(10):
            pos = start + offset - 0x90 + row
            cell = select(8 * i, row * 8, i >= 16)
            stored = changes.setdefault(pos, slots[cell])
            assert stored == slots[cell]
    for pos, slot in changes.items():
        data[pos] = slot
