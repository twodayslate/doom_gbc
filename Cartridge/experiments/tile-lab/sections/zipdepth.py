"""Encode v90 paired depth, materials and step stacks as independent ROM views."""

from itertools import groupby
from pathlib import Path
import struct

LIMIT = 4000


def transform(src):
    """Replace the paired transfer body only. Keep bank switching and lookup."""
    asm = Path(__file__).with_suffix(".asm").read_text()
    start = src.index("Transfer:\n")
    end = src.index("\n.record\n", start) + 1
    return src[:start] + asm + src[end:]


def distance(f):
    d = f & 127
    return d if d < 64 else (2 * d - 64 if d < 96 else 4 * d - 256)


def runs(values, factor):
    for v, group in groupby(values):
        n = len(list(group))
        assert v % factor == 0 and v // factor < 16
        while n:
            span = min(16, n)
            yield 16 * (v // factor) + span - 1
            n -= span


def clips(buf, raw):
    pos = 0
    pending = bytearray()

    def flush():
        if pending:
            buf.append(len(pending))
            buf.extend(pending)
            pending.clear()

    while pos < len(raw):
        # References borrow already encoded bytes, without dependency on
        # a previously rendered pose. Search cost is paid only at build.
        first = raw[pos : pos + 5]
        if len(first) == 5 and first in buf:
            flush()
            low, high = 5, min(127, len(raw) - pos)
            while low < high:
                n = (low + high + 1) // 2
                if raw[pos : pos + n] in buf:
                    low = n
                else:
                    high = n - 1
            offset = buf.index(raw[pos : pos + low]) - (len(buf) + 3)
            buf.extend(struct.pack("<Bh", 128 + low, offset))
            pos += low
        else:
            pending.append(raw[pos])
            pos += 1
            if len(pending) == 127:
                flush()
    flush()
    buf.append(0)


def append(buf, row):
    # The clip length byte wraps after 255. Per-post counts retain the
    # complete length even for 160 active steps, the engine's limit.
    assert max(row[81:101]) <= 8
    assert len(row) == 101 + 3 * sum(row[81:101])
    assert (len(row) - 81) & 255 == row[80]
    for d, f in zip(row[:20], row[60:80], strict=True):
        buf.append(f)
        if f:
            assert distance(f) == d, (f, d)
        else:
            buf.append(d)
    buf.extend(row[40:60])
    buf.extend(runs(row[20:40], 5))
    buf.extend(runs(row[81:101], 1))
    clips(buf, row[101:])


def unpack(buf, p):
    """Host mirror used to verify every chunk before it is published."""
    ds, fs = bytearray(), bytearray()
    for _ in range(20):
        f = buf[p]
        p += 1
        fs.append(f)
        ds.append(distance(f) if f else buf[p])
        p += not f
    tangent = buf[p : p + 20]
    p += 20

    def vector(factor):
        nonlocal p
        out = bytearray()
        while len(out) < 20:
            v = buf[p]
            p += 1
            out.extend([factor * (v >> 4)] * (1 + (v & 15)))
        assert len(out) == 20
        return out

    materials = vector(5)
    stack = vector(1)
    while buf[p]:
        cmd = buf[p]
        p += 1
        n = cmd & 127
        if cmd & 128:
            delta = struct.unpack_from("<h", buf, p)[0]
            p += 2
            src = p + delta
            assert 0 <= src and src + n <= p - 3
        else:
            src = p
            p += n
        stack.extend(buf[src : src + n])
    return bytes(
        ds + materials + tangent + fs + bytes([len(stack) & 255]) + stack
    ), p + 1


def pack(rows, put):
    """Publish independent bank-local chunks and return one MBC5 pointer per key."""
    pointers = {}
    buf = bytearray()
    offsets = {}

    def commit():
        bank, address = struct.unpack("<BH", put(bytes(buf)))
        assert 0x4000 <= address and address + len(buf) <= 0x8000
        for key, p in offsets.items():
            pointers[key] = struct.pack("<BH", bank, address + p)
        offsets.clear()
        buf.clear()

    for key, (_, payload) in rows.items():
        p = len(buf)
        append(buf, payload)
        if len(buf) > LIMIT:
            del buf[p:]
            commit()
            p = 0
            append(buf, payload)
        assert len(buf) <= LIMIT
        decoded, end = unpack(buf, p)
        assert decoded == payload and end == len(buf)
        offsets[key] = p
    if buf:
        commit()
    return pointers
