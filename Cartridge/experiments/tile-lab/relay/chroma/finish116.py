"""Resident 8×8 finishes for Shared Tiles. No per-frame texture upload."""

import numpy as np
from compile_relay import PAGE, checksum
from shared import SLOTS
import load91
from walls91 import pack
from native import pixels
from encode import variants

ATLAS = 498 * PAGE
BASE = 117 * PAGE
LIGHT = 233 * PAGE + 0x7173
SLOTS_ALL = [*SLOTS, *[(8, t) for t in range(227, 256)]]
RAMP = [
    [(2, 2, 2), (4, 4, 4), (6, 6, 6), (9, 9, 9)],
    [(4, 4, 4), (11, 11, 11), (14, 14, 14), (24, 24, 24)],
    [(3, 3, 2), (6, 5, 4), (10, 8, 5), (13, 11, 10)],
    [(1, 2, 1), (3, 4, 2), (5, 6, 4), (9, 11, 5)],
    [(1, 1, 6), (0, 0, 9), (4, 4, 4), (14, 10, 6)],
]
LIGHTS = [
    RAMP[0],
    [(4, 4, 4), (9, 9, 9), (12, 12, 11), (16, 15, 13)],
    [(3, 3, 3), (5, 5, 5), (10, 10, 9), (15, 15, 15)],
]


def colors(ramps):
    return (np.asarray(ramps) @ [1, 32, 1024]).astype("<u2").tobytes()


def tint(data):
    p = ATLAS + 3840
    assert (
        data[p : p + 40].hex()
        == "42088410c6182925c6186b2d104239674308a610ea148f2541048308c51047112114622cc61c4e19"
    )
    assert (
        data[LIGHT : LIGHT + 24].hex()
        == "42088410c6182925a5104a25cd3193464208a5142921ce31"
    )
    data[p : p + 40] = colors(RAMP)
    data[LIGHT : LIGHT + 24] = colors(LIGHTS)
    assert data[p : p + 8] == data[LIGHT : LIGHT + 8]


# Ink 3 is reserved for HUD digits on equipment palette 3. The blue
# cabinets have a metal upright, recessed sockets and a thin status bar.
MASKS = {
    240: "22000000 22000000 22001110 22000000 22000000 22000000 22001110 22000000",
    241: "22000000 22000000 22001110 22000000 22222222 22000000 22001110 22000000",
    242: "10000000 10000000 10000000 10000000 10000000 10000000 10000000 10000000",
    243: "22222222 22222222 22200000 22200000 22222222 22222222 22200000 22200000",
    # Ribbed riser faces. Keep the dark lips in their projected rows.
    244: "22222222 22222222 22212222 22212222 22212222 22212222 22222222 22222222",
    245: "11111111 22222222 22222222 22222222 22212222 22212222 22222222 22222222",
    247: "00000000 00000000 10000000 10000000 10000000 00000000 00000000 00000000",
    # Lit metal, cast door and recessed track.
    249: "11111111 11111111 11111111 11111111 11111111 11111111 11111111 22222222",
    250: "02111111 02111111 02111111 02111111 02111111 02111111 02111111 02111111",
    251: "33332333 33332333 33332333 33332333 33332333 33332333 33332333 33332333",
    252: "01222210 01233210 01222210 00000000 01222210 01222210 01233210 01222210",
    # 256 and 267 are also referenced by the riser lookup.
    257: "00000000 00000000 00000000 00000000 00000000 00000000 10000000 10000000",
    258: "11101111 11101111 11101111 11101111 11101111 11101111 11101111 11101111",
    260: "11121111 11121111 11121111 11121111 11121111 11121111 11121111 11121111",
    261: "11111111 11111111 11111111 11111111 22222222 11111111 11111111 11111111",
}


def pattern(s):
    rows = s.split()
    assert len(rows) == 8 and all(len(row) == 8 for row in rows)
    return np.array([[int(c) for c in row] for row in rows], dtype="u1")


def install(data, extra):
    old = pixels(np.frombuffer(data, "u1", 3840, ATLAS)).reshape(240, 8, 8)
    atlas = pixels(np.frombuffer(data, "u1", load91.SIZE, load91.OFFSET)).reshape(
        29, 8, 8
    )
    ink = variants(old).reshape(-1, 64).astype("i4")
    # Evict only extension tiles. The paired cache uses the 240 base
    # patterns, as do the deck, control and shoreline tables.
    evicted = set(MASKS) | set(extra)
    assert evicted <= set(range(240, 269)) - {256, 267}
    replacements = {}
    for k in evicted:
        diff = ((ink - atlas[k - 240].reshape(64)) ** 2).sum(1)
        for blue in (False, True):
            valid = np.where((ink.max(1) < 3) | (not blue), diff, 10000)
            flip, t = divmod(int(valid.argmin()), 240)
            replacements[k, blue] = (t, flip << 5)
    for k, v in MASKS.items():
        atlas[k - 240] = pattern(v)
    data[load91.OFFSET : load91.OFFSET + load91.SIZE] = pack(atlas)
    return replacements


def tables(data, evicted):
    # v101's order in bank 118. Process the original wall strip family,
    # never world coordinates, scene IDs, view directions or camera poses.
    columns = np.frombuffer(data, "u1", 4096, BASE + 0x5400).reshape(8, 512)
    table = np.frombuffer(data, "u1", 7168, BASE + 0x6400).reshape(14, 2, 256)
    assert [(int(z.min()), int(z.max())) for z in columns] == [
        (0, 27),
        (28, 53),
        (54, 72),
        (73, 114),
        (115, 128),
        (129, 196),
        (197, 220),
        (221, 250),
    ]
    for family, strip in enumerate(columns):
        for x in range(int(strip.min()), int(strip.max()) + 1):
            for row, y in enumerate((0, 1, 3, 2, 6, 7, 5, 4, 12, 13, 9, 8, 10, 11)):
                tid, a = map(int, table[row, :, x])
                source = SLOTS_ALL.index((a & 8, tid))
                pal = a & 7
                tile, flip = evicted.get((source, pal == 3), (source, 0))
                orient = (a & 96) ^ flip
                if family == 3 and pal == 3:
                    p = source
                    # Keep a full divider on every third row. Put the
                    # hardware flip on the entire cabinet, including rim.
                    if p in (245, 246, 265, 225, 13, 17, 0, 1, 2, 252, 47, 83):
                        tile = (
                            243
                            if p in (2, 246, 83, 13, 17)
                            else (242 if p in (0, 1, 225) else 240)
                        )
                        if y % 3 == 1 and tile == 240:
                            tile = 241
                        orient = (a & 32) ^ (32 if p in (13, 265) else 0)
                elif family == 2 and source in (0, 1, 2):
                    tile = {0: 257, 1: 258 if y % 4 else 1, 2: 2}[source]
                elif family in (0, 4, 7) and source == 0:
                    tile = 257
                elif family in (1, 5, 6) and source in (1, 2, 3):
                    if source == 1:
                        tile = 260 if y % 4 else 261
                    elif source == 2:
                        tile = 2
                    elif family == 5 and pal == 1:
                        tile = 251
                b, t = SLOTS_ALL[tile]
                table[row, :, x] = t, b | pal | orient
    # The split lookup is used for any height change, including clipped
    # risers. Only replace the exact four pre-existing uniform shapes.
    for i in range(134):
        pos = BASE + 0x4600 + i
        a = data[pos + 256]
        old = SLOTS_ALL.index((a & 8, data[pos]))
        assert (old, a & 7 == 3) not in evicted
        if a & 7 == 2 and old == 1:
            data[pos] = SLOTS_ALL[261][1]
            data[pos + 256] = 10
        elif a & 7 == 1 and old in (0, 2, 18):
            new = {0: 247, 2: 244, 18: 245}[old]
            b, t = SLOTS_ALL[new]
            data[pos] = t
            data[pos + 256] = (a & 0x67) | b
    # Each of the four texture phase pages contains the same door tags.
    for phase in range(4):
        for tag in (44, 45, 46, 47):
            pos = BASE + 0x4C00 + phase * 256 + tag * 2
            a = data[pos + 1]
            src = SLOTS_ALL.index((a & 8, data[pos]))
            if tag in (44, 45) and src in (55, 89, 1):
                k = 250 if src == 89 else 249
                data[pos : pos + 2] = bytes([SLOTS_ALL[k][1], 10])
            if tag in (46, 47) and src in (90, 91):
                data[pos : pos + 2] = bytes([SLOTS_ALL[252][1], 9])


def patch(rom, *, palette=True, detail=True, sky=False):
    data = bytearray(rom)
    if palette:
        tint(data)
    if detail:
        evicted = install(data, (264, 265) if sky else ())
        tables(data, evicted)
    result = checksum(data)
    if sky:
        import sky116

        assert detail
        return sky116.patch(result)
    return result
