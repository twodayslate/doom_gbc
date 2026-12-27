"""Inject live openings into SRAM3, then call bank 250 player_sector directly."""

from argparse import ArgumentParser
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from struct import pack
from hashlib import sha256
from pyboy import PyBoy
from columns102 import save
from compile_relay import checksum

SP = 0xCF00
ZONE, LEAF, PREV, FRONT, BACK = 3, 31, 33, 128, 192
BAD = (255, 0xA5)
OPEN = (ZONE, ZONE)
CROSS = (LEAF, LEAF)
X, Y = 1856, 1600  # Both at cell offset 64, box [80,111].
WIDTH, HEIGHT = 39, 31


@dataclass(frozen=True)
class Case:
    kind: str
    expected: tuple
    lines: tuple = ()
    heights: tuple = ()
    x: int = X
    y: int = Y
    dx: int = 1
    dy: int = 1
    zone: int = ZONE
    leaf: int = LEAF


def line(at=102, horizontal=False, front=FRONT, back=BACK, flags=0, diag=None):
    if diag:
        nx, ny, d = diag
        box = (0, 191, 0, 191)
        ax, ay = X - d, Y
    elif horizontal:
        box = (0, 191, at, at)
        ax, ay, nx, ny = X, Y + at - 96, 0, 1
    else:
        box = (at, at, 0, 191)
        ax, ay, nx, ny = X + at - 96, Y, 1, 0
    return pack("<4BHHhh3B", *box, ax, ay, nx, ny, front, back, flags)


def cases():
    for axis, limit in [("x", 128 * WIDTH), ("y", 128 * HEIGHT)]:
        for p in (0, 1, 127, 128, limit - 1, limit, limit + 1, 32767, 32768, 65535):
            yield Case("bounds", OPEN if p < limit else BAD, **{axis: p})
    yield Case("zone", BAD, zone=193)
    yield Case("zone", BAD, leaf=255, dx=16)
    for d in (-17, -16, -15, -1, 0, 1, 15, 16, 17):
        for axis in ["dx", "dy"]:
            yield Case("length", CROSS if abs(d) > 15 else OPEN, **{axis: d})
    for horizontal in [False, True]:
        for p in range(78, 115):
            overlap = 80 < p <= 111
            for d in (-15, -5, -1, 0, 1, 5, 15):
                crossing = min(96 - d, 96) <= p <= max(96 - d, 96)
                yield Case(
                    "axis",
                    CROSS if overlap and crossing else OPEN,
                    (line(p, horizontal),),
                    dx=d,
                    dy=d,
                )
            for flags, back in [(1, BACK), (2, BACK), (3, BACK), (0, 255)]:
                solid = flags & 1 or back == 255
                yield Case(
                    "blocking",
                    BAD if overlap and solid else CROSS if p == 96 else OPEN,
                    (line(p, horizontal, back=back, flags=flags),),
                    dx=0,
                    dy=0,
                )
    for nx, ny in [(1, 1), (1, -1), (3, -7), (7, 3), (256, -128), (1024, 1024)]:
        for d in range(-64, 65):
            intersects = abs(nx * d) < 16 * (nx + abs(ny))
            for flags in [0, 1]:
                expected = (BAD if flags else CROSS) if intersects else OPEN
                yield Case("diagonal", expected, (line(diag=(nx, ny, d), flags=flags),))
    for floor in [-128, -127, -32, -4, -3, -1, 0, 1, 20, 116, 120, 121, 127]:
        for delta in [-255, -5, -1, 0, 2, 3, 4, 5, 255]:
            previous = floor - delta
            if not -128 <= previous <= 127:
                continue
            for gap in [-1, 0, 1, 6, 7, 8, 255]:
                ceil = floor + gap
                if not -128 <= ceil <= 127:
                    continue
                allowed = delta <= 3 and gap >= 7
                base = ((PREV, previous, 127), (ZONE, floor, ceil))
                yield Case("destination", OPEN if allowed else BAD, heights=base)
                for support in [FRONT, BACK]:
                    levels = (
                        (PREV, previous, 127),
                        (ZONE, -128, 127),
                        (FRONT, -128, 127),
                        (BACK, -128, 127),
                        (support, floor, ceil),
                    )
                    expected = (
                        (ZONE, support if floor > -128 else ZONE) if allowed else BAD
                    )
                    yield Case("door", expected, (line(),), levels)
    # Rejected lines must advance to the next record. A tie between two
    # higher supports belongs to the first one until the destination ties.
    for count in [0, 1, 7, 16, 17, 35]:
        prefix = (line(80, flags=1),) * count
        for ceil in (4, 8, 9, 10, 127):
            v = ((FRONT, 3, 127), (BACK, 3, ceil))
            yield Case(
                "multi",
                (ZONE, FRONT) if ceil >= 10 else BAD,
                prefix + (line(), line(front=BACK, back=FRONT)),
                v,
            )
            yield Case("multi", BAD, prefix + (line(), line(back=255)), v)


def prepare(m, q):
    m[0xC100:0xC102] = bytes([WIDTH, HEIGHT])
    m[0xC106] = 193
    m[0xC196] = 0
    m[0xC182:0xC186] = pack("<HH", (q.x - q.dx) & 65535, (q.y - q.dy) & 65535)
    m[0xC1AF] = q.zone
    m[0xC2FA] = BAD[1]
    m[0xC2F6:0xC2F8] = pack("<H", (q.y >> 7) * WIDTH + (q.x >> 7))
    m[0xCDF2:0xCDF8] = pack("<HHH", q.x & ~127, q.y & ~127, 0x8000 | q.leaf)
    for s in (ZONE, LEAF, PREV, FRONT, BACK):
        addr = 0xC500 + s * 8
        m[addr : addr + 2] = bytes([0, 127])
    for s, f, c in q.heights:
        addr = 0xC500 + s * 8
        m[addr : addr + 2] = pack("<bb", f, c)
    m[0x4000] = 3
    m[0xA000] = 3
    m[0xB2B2:0xB2B4] = pack("<H", 0xAA00)
    m[0xB2C2] = len(q.lines)
    if q.lines:
        m[0xAA00 : 0xAA00 + 15 * len(q.lines)] = b"".join(q.lines)
    m[0x4000] = 0
    m[0xA000] = 0x5A
    m[SP + 4 : SP + 9] = pack("<HHB", q.x, q.y, PREV)


def run(rom, queries):
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex(
        "f3 af ea ff ff ea 00 30 3e 0a ea 00 00 3e fa ea 00 20 e0 90 3e 04 e0 70 31 00 cf"
    )
    start = 0x150 + len(code)
    code += bytes.fromhex("00 cd e2 4d 00 18 f9")
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m = gb.memory
    result = []
    errors = []
    t0 = None

    def stamp(enter):
        nonlocal t0
        if errors or len(result) == len(queries):
            return
        try:
            q = queries[len(result)]
            assert (
                gb.register_file.SP == SP and m[0xFF90] == 0xFA and m[0xFF70] & 7 == 4
            )
            if enter:
                prepare(m, q)
                t0 = gb._cycles()
            else:
                assert m[0xA000] == 0x5A, ("SRAM bank", q)
                got = (gb.register_file.A, m[0xC2FA])
                assert got == q.expected, (len(result), got, q)
                result.append((*got, gb._cycles() - t0 - 28))
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, start, stamp, True)
        gb.hook_register(0, start + 4, stamp, False)
        for _ in range(100):
            gb.tick(25, False)
            if errors:
                raise errors[0]
            if len(result) == len(queries):
                break
        assert len(result) == len(queries), (len(result), hex(gb.register_file.PC))
    finally:
        gb.stop(save=False)
    return result


def main():
    ap = ArgumentParser()
    for arg in ("before", "after", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    old = args.before.read_bytes()
    new = args.after.read_bytes()
    queries = list(cases())
    a = run(old, queries)
    b = run(new, queries)
    rows = []
    hashes = dict(
        before_sha256=sha256(old).hexdigest(), after_sha256=sha256(new).hexdigest()
    )
    for kind in sorted({q.kind for q in queries}):
        ix = [i for i, q in enumerate(queries) if q.kind == kind]
        assert all(a[i][:2] == b[i][:2] for i in ix)
        rows.append(
            dict(
                kind=kind,
                matched=len(ix),
                blocked=sum(a[i][0] == 255 for i in ix),
                before_cycles=sum(a[i][2] for i in ix),
                after_cycles=sum(b[i][2] for i in ix),
                **hashes,
            )
        )
    save(args.output, rows)
    print(len(queries), "matches", sum(r["blocked"] for r in rows), "blocked")


if __name__ == "__main__":
    main()
