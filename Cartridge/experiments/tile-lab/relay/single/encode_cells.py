"""Precompute the shared-tile result of each native two-band material code."""

import numpy as np
from compile_relay import PAGE, WALL, EDGES


def tables(rom):
    fast = np.frombuffer(rom, "u1", 40 * 256, 234 * PAGE + 512).reshape(8, 5, 256)
    pairs = np.frombuffer(rom, "u1", 4352, 249 * PAGE + 0x300).reshape(17, 128, 2)

    def pair(p, t):
        value = pairs[p + 1 - (t >> 7), t % 128]
        assert value.any(), (p, t)
        return value.tobytes()

    phases = [(0, 1), (2, 1), (2, 3), (4, 3)]
    groups = [set() for i in range(4)]

    def key(m, c):
        return b"".join(pair(int(fast[m, a, c]), int(fast[m, t, c])) for t, a in phases)

    # Only these five codes feed relief_pass. Their original bit two
    # distinguishes neutral slabs from the warm deck after mirroring.
    planes = {}
    for code in range(256):
        tile = fast[0, 0, code]
        if 144 <= tile <= 148:
            attr = {144: 1, 145: 0, 146: 0, 147: 0, 148: 5}[int(tile)]
            assert (fast[:, :, code] == [tile, attr, tile, attr, tile]).all()
            planes[code] = int(tile)
    assert len(planes) == 12
    # Collect offsets in a stable order before assigning slots.
    tags = np.empty((8, 256), dtype="u1")
    for m in range(8):
        for c in range(256):
            if c in planes or any(c in e for e in EDGES[:5]):
                continue
            i = 1 if c in WALL else 2 if c in EDGES[5] else 3 if c in EDGES[6] else 0
            groups[i].add(key(m, c))
    assert list(map(len, groups)) == [66, 55, 8, 8]
    fixed = sorted(groups[0]) + sorted(groups[1])
    caps = sorted(groups[2]) + sorted(groups[3])
    remap = bytes(fixed.index(k) * 2 for k in caps)
    result = bytearray(1024)
    for j, k in enumerate(fixed):
        for y in range(4):
            idx = y * 256 + j * 2
            result[idx : idx + 2] = k[2 * y : 2 * y + 2]
    for m in range(8):
        for c in range(256):
            edge = next((i for i, g in enumerate(EDGES) if c in g), None)
            if c in planes:
                tag = planes[c]
            elif edge is not None and edge < 5:
                tag = 137 + edge
            elif edge is not None:
                tag = 121 + caps.index(key(m, c), 8 * (edge - 5))
            elif c in WALL:
                tag = fixed.index(key(m, c), 66)
            else:
                tag = fixed.index(key(m, c))
            tags[m, c] = tag
    # Two palettes of dry interiors, one of wet contours. Outer rows
    # continue to index the original $5200 and $5300 deck pages.
    surfaces = bytearray(512)
    for t in [144, 145, 146, 147, 148, *range(151, 233)]:
        p = 1 if t in (144, 151, 152) else 5 if t == 148 or 153 <= t <= 206 else 0
        j = (t * 2) & 255
        surfaces[j : j + 2] = pair(p, t)
        if p == 5:
            surfaces[256 + j : 258 + j] = pair(1, t)
    surfaces[:16] = remap
    surfaces[216:252] = bytes(0x44 + i // 5 for i in range(36))
    return tags.tobytes() + result + surfaces
