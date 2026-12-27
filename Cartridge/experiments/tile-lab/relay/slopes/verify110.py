"""Run native sector transitions on identical inputs and compare the actual writes."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
from struct import pack

from pyboy import PyBoy

from bench110 import BEFORE, OUT, PIN, check_layout
from compile_relay import PAGE, checksum
from columns102 import save

BASE = 114 * PAGE
GUARD = bytes(range(128, 164))


def cases():
    # A wet near floor can produce either the short lip or a tall face.
    # The near floor also controls the surface that ends there on a drop.
    for near, far, kind in (
        (13, 1, "wet"),
        (0, 24, "dry"),
        (55, 5, "pool"),
        (24, 13, "pattern"),
    ):
        for z in range(128):
            for a, b in (
                (-1, 0),
                (41, 40),
                (40, 41),
                (11, 14),
                (11, 16),
                (14, 11),
                (17, 8),
                (15, 22),
                (14, 15),
                (16, 16),
            ):
                yield kind, near, far, 0, 28, z, a, b, 31, 24
        for top in range(29):
            for bottom in range(top, 29):
                for a, b in ((11, 14), (11, 19), (17, 11)):
                    yield kind, near, far, top, bottom, 85, a, b, 27, 27
    # Clamped ceilings, paired sky and patterned ceilings. Reuse the same
    # entry as the floor cases so that the continuation is exercised too.
    for near, far in ((0, 1), (5, 13), (24, 25), (5, 24), (24, 5)):
        for z in range(128):
            for hi, lo in (
                (41, 40),
                (40, 17),
                (29, 18),
                (22, 21),
                (19, 8),
                (2, -1),
                (-1, -2),
            ):
                yield "upper", near, far, z % 8, 28 - z % 5, z, 14, 16, hi, lo


def harness(rom):
    # Only the sandbox boot and the two exits are redirected. The CPU
    # enters with the corrected depth in HRAM, A = near and C = far.
    data = bytearray(rom)
    assert rom[BASE + 0x41BB : BASE + 0x41C0] == bytes.fromhex("5f 6f 26 d9 46")
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex(
        "f3 31 00 cf 3e 0a ea 00 00 3e 73 ea 00 20 3e 03 ea 00 40 af ea 00 c0 3e a5 ea 01 c0"
    )
    wait = 0x150 + len(code)
    code += bytes.fromhex("fa 00 c0 a7 28 fa f0 af 4f f0 a4 c3 bb 41")
    for pc, stop in ((0x419F, 1), (0x411D, 2)):
        data[BASE + pc : BASE + pc + 3] = bytes([0xC3]) + pack("<H", 0x150 + len(code))
        code += (
            bytes([0x3E, stop])
            + bytes.fromhex("ea 02 c0 af ea 00 c0 c3")
            + pack("<H", wait)
        )
    data[0x150 : 0x150 + len(code)] = code
    return checksum(data)


def draw(rom, queries):
    gb = PyBoy(BytesIO(harness(rom)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m = gb.memory
    results = []
    try:
        gb.tick(120, False)
        assert m[0xC001] == 165
        for i, q in enumerate(queries):
            kind, near, far, top, bottom, z, a, b, hi, lo = q
            page = 2 + i % 2
            col = i % 20
            ptr = 0xA700 + col * 28
            marker = 0xD6D4 + col
            naddr = 0xD3C0 + col
            pair = 0xD280 + col * 16
            height = 0xD540 + col * 8
            n = (i // 20) % 9
            m[0xFF70] = page
            m[0xC1B1] = 255
            m[0xCE04] = 0
            m[0xFFA0:0xFFB0] = bytes(
                (
                    top,
                    bottom,
                    96,
                    z,
                    near,
                    4,
                    0,
                    0,
                    col,
                    ptr & 255,
                    ptr >> 8,
                    95,
                    0,
                    0,
                    i & 255,
                    far,
                )
            )
            m[0xD800 + near] = 96 + a
            m[0xD800 + far] = 96 + b
            m[0xD900 + near] = 96 + hi
            m[0xD900 + far] = 96 + lo
            m[marker] = 28
            m[7, naddr] = n
            m[7, pair - 1 : pair + 17] = GUARD[:18]
            m[7, height - 1 : height + 9] = GUARD[:10]
            m[3, ptr - 4 : ptr + 32] = GUARD
            m[0xC002] = 0
            m[0xC000] = 1
            for _ in range(3):
                gb.tick(1, False)
                if not m[0xC000]:
                    break
            assert not m[0xC000] and gb.register_file.SP == 0xCF00, (i, q)
            assert m[0xFF70] & 7 == page and m[0xC002] in (1, 2) and m[0xFFA4] == far, (
                i,
                q,
            )
            out = bytes(m[3, ptr - 4 : ptr + 32])
            assert (
                out[: 4 + top] == GUARD[: 4 + top]
                and out[4 + bottom :] == GUARD[4 + bottom :]
            ), (i, q, out)
            pairs = bytes(m[7, pair - 1 : pair + 17])
            heights = bytes(m[7, height - 1 : height + 9])
            # Independent model of the one newly occupied support slot.
            level = min(39, max(0, max(a, b)))
            row = rom[BASE + 0x6A00 + (level >> 1) * 256 + z * 2 + (level & 1)]
            add = n < 8 and row < 28 and a != b
            assert m[7, naddr] == n + add and m[0xCE04] == int(add), (i, q)
            expected = bytearray(GUARD[:18])
            h = bytearray(GUARD[:10])
            if add:
                expected[1 + 2 * n : 3 + 2 * n] = bytes(
                    (rom[BASE + 0x5880 + z], 4 * row)
                )
                h[n + 1] = 96 + max(a, b)
            assert pairs == expected and heights == h, (i, q)
            results.append((out, m[0xC002], m[marker], m[0xFFA0], m[0xFFA1], add))
    finally:
        gb.stop(save=False)
    return results


def main():
    old = BEFORE.read_bytes()
    assert sha256(old).hexdigest() == PIN
    new = (OUT / "both.gbc").read_bytes()
    check_layout(new)
    assert all(old[BASE + 0x5760 + i] & 1 for i in (13, 55))
    queries = list(cases())
    reference, actual = (draw(rom, queries) for rom in (old, new))
    counts = Counter()
    for q, x, y in zip(queries, reference, actual, strict=True):
        assert x == y, (q, x, y)
        counts[q[0], x[0] != GUARD, x[-1]] += 1
    rows = [
        dict(
            group=kind,
            paint=int(changed),
            clip=int(clip),
            cases=count,
            before_sha256=PIN,
            after_sha256=sha256(new).hexdigest(),
        )
        for (kind, changed, clip), count in sorted(counts.items())
    ]
    save(OUT / "edge-checks.csv", rows)
    print(len(queries), "native crossings matched")


if __name__ == "__main__":
    main()
