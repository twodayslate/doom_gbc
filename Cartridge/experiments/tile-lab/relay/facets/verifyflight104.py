"""Compare missile setup and floor/ceiling tests directly in both native builds."""

from io import BytesIO
from struct import pack
from random import Random
from pyboy import PyBoy
from compile_relay import PAGE, checksum

BASE = 241 * PAGE
SP = 0xCDB0


def probe(rom, entry):
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex("f3 3e f2 ea 00 20 3e 04 e0 70 af ea 00 c0 3e a5 ea 01 c0")
    wait = 0x150 + len(code)
    code += bytes.fromhex("fa 00 c0 a7 28 fa 31") + pack(
        "<H", SP + 59 if entry == 0x5E9F else SP
    )
    code += bytes.fromhex("fa 03 c0 5f fa 02 c0 c3") + pack("<H", entry)
    for pc, status in [(0x5F9B, 1), (0x616D, 2), (0x6706, 3)]:
        data[BASE + pc : BASE + pc + 3] = b"\xc3" + pack("<H", 0x150 + len(code))
        code += (
            bytes([0x3E, status])
            + bytes.fromhex("ea 04 c0 af ea 00 c0 c3")
            + pack("<H", wait)
        )
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    gb.tick(120, False)
    return gb


def call(gb, a, e):
    m = gb.memory
    assert m[0xC001] == 0xA5 and not m[0xC000]
    m[0xC002] = a
    m[0xC003] = e
    m[0xC004] = 0
    m[0xC000] = 1
    for _ in range(3):
        gb.tick(1, False)
        if not m[0xC000]:
            break
    assert not m[0xC000] and gb.register_file.SP == SP and m[0xFF70] & 7 == 4
    return m[0xC004]


def slots(i):
    return (0xDDE0 + 8 * i if i < 6 else 0xDD00 + 8 * (i - 6)), 0xDD50 + 6 * i


def setup(rom):
    gb = probe(rom, 0x5E9F)
    m = gb.memory
    try:
        for i in range(16):
            s, f = slots(i)
            for steps in (0, 1, 2, 3, 127, 128, 255):
                m[SP : SP + 61] = b"\xcc" * 61
                assert call(gb, i, steps) == 1
                expected = pack(
                    "<HHHBB8H",
                    i,
                    s,
                    f,
                    0,
                    int(steps > 1),
                    s + 6,
                    s + 7,
                    f + 2,
                    s,
                    s + 2,
                    f,
                    s + 4,
                    f + 4,
                )
                assert bytes(m[SP + 2 : SP + 26]) == expected, (
                    i,
                    steps,
                    bytes(m[SP + 2 : SP + 26]).hex(),
                    expected.hex(),
                )
                assert bytes(m[SP + 54 : SP + 61]) == bytes(
                    [steps, i, 0, 6 * i, 0, 204, 204]
                )
        return 16 * 7
    finally:
        gb.stop(save=False)


def cases():
    rng = Random(104)
    for i in range(16):
        for floor, ceiling in (
            (-128, -120),
            (-12, 12),
            (-1, 0),
            (0, 0),
            (0, 1),
            (0, 20),
            (8, 10),
            (120, 127),
        ):
            for z in (
                -32768,
                -32767,
                -1,
                0,
                1,
                32639,
                32640,
                32767,
                *(floor * 128 + j for j in (-1, 0, 1)),
                *(ceiling * 128 - 128 + j for j in (-1, 0, 1)),
            ):
                yield i, rng.randrange(255), floor, ceiling, z
    for _ in range(512):
        yield (
            rng.randrange(16),
            rng.randrange(255),
            rng.randrange(-128, 128),
            rng.randrange(-128, 128),
            rng.randrange(-32768, 32768),
        )


def admit(rom):
    gb = probe(rom, 0x608D)
    m = gb.memory
    result = []
    try:
        for n, (i, sector, lo, hi, z) in enumerate(cases()):
            s, f = slots(i)
            p = 0xC500 + 8 * sector
            m[p : p + 2] = bytes((lo & 255, hi & 255))
            m[0xDD00:0xDE10] = b"\xcc" * 272
            m[SP : SP + 61] = b"\xcc" * 61
            m[SP + 16 : SP + 22] = pack("<HHH", s, s + 2, f)
            m[SP + 26 : SP + 30] = pack("<HH", n, 65535 - n)
            m[SP + 50 : SP + 52] = pack("<h", z)
            m[SP + 55] = i
            status = call(gb, sector, 0)
            valid = z >= lo * 128 and ((z + 128 + 32768) % 65536 - 32768) <= hi * 128
            assert status == (2 if valid else 3), (n, i, lo, hi, z, status)
            expected = bytearray(b"\xcc" * 272)
            if valid:
                expected[s - 0xDD00 : s - 0xDD00 + 4] = pack("<HH", n, 65535 - n)
                expected[f - 0xDD00 : f - 0xDD00 + 2] = pack("<h", z)
                expected[0xD0 + i] = ((z >> 7) - 1) & 255
            assert bytes(m[0xDD00:0xDE10]) == expected, (n, i, z)
            stack = bytes(m[SP : SP + 61])
            result.append(
                (
                    status,
                    stack
                    if valid
                    else stack[:30] + stack[32:52] + stack[54:57] + stack[59:],
                )
            )
        return result
    finally:
        gb.stop(save=False)


def live_steps(rom, route):
    """Check that the pointers calculated once survive the collision loop."""
    from frame98 import camera, measure, collect, ROUTES, VIEW_SHARED
    from collections import Counter

    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    loops = Counter()
    try:
        gb = c.view(*pose, VIEW_SHARED)

        def step(_):
            m = gb.memory
            sp = gb.register_file.SP
            i = m[sp + 55]
            s, f = slots(i)
            d = m[sp + 56]
            end = m[sp + 54]
            ptr = bytes(m[sp + 16 : sp + 26])
            exp = pack("<HHHHH", s, s + 2, f, s + 4, f + 4)
            loops[(end, d, ptr == exp and i < 16)] += 1

        gb.hook_register(242, 0x5F9B, step, None)
        result = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1]
    assert loops and all(valid and step <= limit for limit, step, valid in loops)
    return {(limit, step): n for (limit, step, _), n in loops.items()}


def check(before, after):
    count = setup(before)
    assert setup(after) == count
    a, b = admit(before), admit(after)
    assert a == b
    old, new = [live_steps(rom, "walkway-offset") for rom in (before, after)]
    assert all(counts[1, 0] and counts[2, 1] for counts in (old, new))
    return dict(
        before_visits=sum(old.values()),
        after_visits=sum(new.values()),
        before_second_steps=old[2, 1],
        after_second_steps=new[2, 1],
        setup=count,
        heights=len(a),
        accepted=sum(v[0] == 2 for v in a),
        rejected=sum(v[0] == 3 for v in a),
    )


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    if not __debug__:
        raise RuntimeError("Enable assertions for the missile test")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(check(args.before.read_bytes(), args.after.read_bytes()))
