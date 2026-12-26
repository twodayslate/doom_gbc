"""Compile sidedef materials and paired half-tile profiles, without reference images."""

from collections import Counter, defaultdict
from math import ceil
import struct
import numpy as np
from compile_relay import PAGE
from encode import variants
import fast_materials as materials
import load91
from measure90 import Wad, WAD
from native import pixels
from shared import SLOTS

STEP, STEEL, OLIVE, DARK, BRONZE, TRIM = range(6)


def family(texture):
    if texture.startswith("STEP"):
        return STEP
    if texture.startswith("STARTAN"):
        return STEEL
    if texture.startswith(("SLAD", "BROWNGRN", "NUKE")):
        return OLIVE
    if texture.startswith(("STARG", "TEKWALL4", "COMP")):
        return DARK
    if texture.startswith("BROWN"):
        return TRIM
    return BRONZE


def shores():
    data = materials.level_chunks(Wad(WAD), 1, 1)
    rows = struct.iter_unpack("<hh8s8shhh", data["SECTORS"])
    return bytes(materials.name(r[2]).startswith("NUKAGE") for r in rows)


def sectors():
    data = materials.level_chunks(Wad(WAD), 1, 1)
    floors = [row[0] for row in struct.iter_unpack("<hh8s8shhh", data["SECTORS"])]
    sides = list(struct.iter_unpack("<hh8s8s8sH", data["SIDEDEFS"]))
    assert len(floors) == 85
    votes = defaultdict(Counter)
    for *_, right, left in struct.iter_unpack("<7H", data["LINEDEFS"]):
        if left == 65535:
            continue
        for near, far in ((left, right), (right, left)):
            src, dst = sides[near][-1], sides[far][-1]
            height = floors[dst] - floors[src]
            tex = materials.name(sides[near][3])
            if height > 0 and tex not in ("-", ""):
                bucket = (height > 16) + (height > 48)
                votes[dst, bucket][family(tex)] += 1
    out = bytearray(768)
    for sec in range(len(floors)):
        for k in range(3):
            choice = STEP if not k else DARK
            for j in sorted(range(3), key=lambda j: abs(j - k)):
                counts = votes[sec, j]
                if counts:
                    choice = STEP if STEP in counts else counts.most_common(1)[0][0]
                    break
            out[k * 256 + sec] = 18 + 8 * choice
    return out


def fractions(rom):
    # Screen Y before rounding to a 4-pixel band. Check the same depth
    # domain as the production projector, including tie behavior.
    distances = (
        [max(1, d) for d in range(0, 256, 4)]
        + list(range(256, 512, 8))
        + list(range(512, 1024, 16))
    )
    edges = bytearray()
    for row in range(12, 22):
        for i, d in enumerate(distances):
            pos = 56 + (41 - 8 * (row - 14)) * 320 / (3 * d)
            band = rom[114 * PAGE + 0x6A61 + row * 128 + i]
            assert band == max(0, min(28, ceil(pos / 4 - 0.5))), (row, i, pos, band)
            edges.append(max(-1, min(2, round(pos) - 4 * band)) & 255)
    return edges


# Body, early/on-time/late crests, toe, sub-band sliver, one-band step.
# Each character selects one ink row in an existing GBC palette.
PROFILES = (
    (1, "2222 3222 1322 1132 1113 2221 1211 1321"),
    (2, "1111 2111 2111 1211 1121 1111 0100 2111"),
    (0, "1111 2111 0211 0021 0002 1110 0100 0210"),
    (1, "0000 1000 1100 1110 1111 0000 0100 0100"),
    (1, "2222 3222 1322 1132 1113 2221 1211 1321"),
    (1, "1111 2111 0211 0021 0002 1110 0100 0210"),
)


def joins(rom, contours):
    raw = (
        rom[498 * PAGE : 498 * PAGE + 3840]
        + rom[load91.OFFSET : load91.OFFSET + load91.SIZE]
    )
    slots = [*SLOTS, *[(8, i) for i in range(227, 256)]]
    masks = variants(pixels(np.frombuffer(raw, "u1"))).reshape(-1, 8, 8).astype("i4")
    assert len(masks) == 4 * len(slots)
    # Only row-uniform masks give a straight contour across adjacent tiles.
    valid = np.flatnonzero((masks == masks[:, :, :1]).all((1, 2)))
    samples = masks[valid, :, 0]
    rows = {
        16 + 8 * i + j: list(map(int, r))
        for i, (_, s) in enumerate(PROFILES)
        for j, r in enumerate(s.split())
    }
    pairs = {}
    index = bytearray(4096)
    for a in range(64):
        for b in range(64):
            if max(a, b) < 16:
                continue
            material = ((a if a >= 16 else b) - 16) // 8
            pal = PROFILES[material][0]

            def half(v):
                if v < 16:
                    # Keep the adjoining floor visible even where both halves
                    # must use the same palette as the vertical face.
                    return [int(pal == 1 and v not in (0, 12))] * 4
                if not contours:
                    return rows[v & 56]
                return rows[v]

            target = half(a) + half(b)
            cost = ((samples - target) ** 2).sum(1)
            slot = int(valid[cost.argmin()])
            flip, n = divmod(slot, len(slots))
            bank, tile = slots[n]
            pair = (tile, bank | pal | (flip << 5))
            index[64 * a + b] = pairs.setdefault(pair, len(pairs))
    assert len(pairs) <= 256
    return index, bytes(v for pair in pairs for v in pair)
