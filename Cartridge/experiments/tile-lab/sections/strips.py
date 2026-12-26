"""Lossless horizontal strips with shared local and extended tile dictionaries."""

from collections import Counter
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

PAGE = 16384
BANK = 457
START = 0x4800
SIZE = 12288
HIT = 0x503B
CHECKED = 0x5051


def pairs(image):
    assert image.dtype == np.uint8 and image.shape == (2, 14, 20)
    return (image[0].astype("i4") + image[1].astype("i4") * 256).tolist()


def layout(frames):
    # Group adjacent poses and refine by assigning each view to the local
    # dictionary with the most covered singletons. Exclude cells that a run
    # can recover from the previous row or left neighbor at no extra cost.
    counts = []
    for frame in frames:
        counts.append(
            Counter(
                x
                for j, r in enumerate(frame)
                for i, x in enumerate(r)
                if (not i or x != r[i - 1]) and (not j or x != frame[j - 1][i])
            )
        )
    groups = [i * 16 // len(frames) for i in range(len(frames))]
    for iteration in range(4):
        usage = [Counter() for _ in range(16)]
        for g, row in zip(groups, counts, strict=True):
            usage[g].update(row)
        books = [{v: i for i, (v, _) in enumerate(r.most_common(224))} for r in usage]
        if iteration < 3:
            groups = [
                max(
                    range(16),
                    key=lambda g: sum(n for v, n in row.items() if v in books[g]),
                )
                for row in counts
            ]
    overflow = Counter()
    for frame, g in zip(frames, groups, strict=True):
        overflow.update(v for row in frame for v in row if v not in books[g])
    extra = {v: i for i, (v, _) in enumerate(overflow.most_common(2048))}
    blob = bytearray(SIZE)
    for g, book in enumerate([*books, extra]):
        for val, i in book.items():
            off = g * 512 + 512 * (i >> 8) + (i & 255)
            blob[off] = val & 255
            blob[off + 256] = val >> 8
    return groups, books, extra, bytes(blob)


def encode(frame, g, local, extra):
    out = bytearray([0x48 + 2 * g])
    for j, row in enumerate(frame):
        # Minimum byte cost per row. Prefer a plain short code over copying
        # one cell, and a long strip over repeated single-cell copies.
        suffix = [b""] * 21
        for i in range(19, -1, -1):
            v = row[i]
            if v in local:
                code = bytes([local[v]])
            elif v in extra:
                addr = extra[v]
                code = bytes([0xE0 + (addr >> 8), addr & 255])
            else:
                code = struct.pack("<BH", 0xE8, v)
            best = code + suffix[i + 1]
            for limit, base in [(11, 0xE8), (12, 0xF3)]:
                if (base == 0xE8 and not j) or (base == 0xF3 and not i):
                    continue
                end = i
                while end < min(20, i + limit) and row[end] == (
                    frame[j - 1][end] if base == 0xE8 else row[i - 1]
                ):
                    end += 1
                if end > i and 1 + len(suffix[end]) < len(best):
                    best = bytes([base + end - i]) + suffix[end]
            suffix[i] = best
        out.extend(suffix[0])
    return bytes(out)


def decode(payload, books):
    src = iter(payload)
    page = next(src)
    rows = []
    for j in range(14):
        row = []
        while len(row) < 20:
            v = next(src)
            if v < 0xE8:
                offset = (
                    (page - 0x48) * 256 + v
                    if v < 0xE0
                    else (v - 0xE0) * 512 + 8192 + next(src)
                )
                row.append(books[offset] + 256 * books[offset + 256])
            elif v == 0xE8:
                row.append(next(src) + 256 * next(src))
            elif v <= 0xF3:
                assert j
                row.extend(rows[-1][len(row) : len(row) + v - 0xE8])
            else:
                row.extend([row[-1]] * (v - 0xF3))
        assert len(row) == 20
        rows.append(row)
    assert next(src, None) is None
    return rows


def pack(maps, put):
    frames = [pairs(a) for a in maps.values()]
    groups, books, extra, blob = layout(frames)
    assert len(blob) == SIZE
    ptr = put(blob, bank=BANK, addr=START)
    assert bytes(ptr) == struct.pack("<BH", BANK - 256, START)
    streams = {}
    for key, frame, g in zip(maps, frames, groups, strict=True):
        payload = encode(frame, g, books[g], extra)
        assert decode(payload, blob) == frame
        streams[key] = payload
    total = sum(map(len, streams.values()))
    print(
        "strips",
        len(maps),
        "streams",
        total,
        "books",
        len(blob),
        "bytes/view",
        round((total + SIZE) / len(maps), 2),
        flush=True,
    )
    result = {}
    for key, payload in sorted(streams.items(), key=lambda kv: -len(kv[1])):
        result[key] = put(payload)
    return {k: result[k] for k in maps}


def patch(buf):
    with TemporaryDirectory() as t:
        obj = Path(t) / "strips.o"
        rom = Path(t) / "strips.bin"
        subprocess.run(
            ["rgbasm", "-Werror", "-o", obj, Path(__file__).with_suffix(".asm")],
            check=True,
        )
        subprocess.run(["rgblink", "-o", rom, obj], check=True)
        data = rom.read_bytes()
    base = 248 * PAGE
    buf[base + 0x4000 : base + 0x4003] = bytes.fromhex("c33b44")
    buf[base + 0x44EA : base + 0x44F0] = bytes.fromhex("2100d0c30340")
    buf[base + HIT : base + HIT + 256] = data[HIT : HIT + 256]
