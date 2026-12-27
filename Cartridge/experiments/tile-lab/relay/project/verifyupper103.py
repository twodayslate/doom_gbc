"""Run lower far-ceiling crossings in both ROMs and compare clipped paint."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack
from pyboy import PyBoy
from bench103 import BEFORE, OUT, PIN
from columns102 import save
from compile_relay import PAGE, checksum

BASE = 114 * PAGE
GUARD = bytes(range(128, 164))
# Two different sector IDs for each of flat, sky and patterned ceilings.
SECTORS = ((0, 1), (5, 13), (24, 25))


def cases():
    for near, _ in SECTORS:
        for _, far in SECTORS:
            for top in range(29):
                for bottom in range(top, 29):
                    yield "aperture", near, far, top, bottom, 85, 29, 18
            for z in range(128):
                # Clamps, equal projected rows, wide spans and one-step changes.
                for hi, lo in [
                    (41, 40),
                    (40, 17),
                    (29, 18),
                    (22, 21),
                    (19, 8),
                    (2, -1),
                    (-1, -2),
                ]:
                    yield "depth", near, far, 0, 28, z, hi, lo
            for angle in range(256):
                yield "angle", near, far, angle % 9, 28, angle % 128, 24, 12


def draw(rom, inputs):
    # Run the native compare at $41bd to set up registers and carry into $41ec.
    # Intercept the two possible floor continuations and leave the stack intact.
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex("f3 31 00 cf 3e 0a ea 00 00 3e 73 ea 00 20 3e 03 ea 00 40")
    # Run one case per request. Keep the CPU in a poll loop between
    # cases, so host writes never depend on emulator breakpoint timing.
    code += bytes.fromhex("af ea 00 c0 3e a5 ea 01 c0")
    wait = 0x150 + len(code)
    code += bytes.fromhex("fa 00 c0 a7 28 fa f0 af 4f f0 a4 c3 bd 41")
    hidden = 0x150 + len(code)
    # Save C and HL from the shortcut that reuses both sector operands.
    code += bytes.fromhex("79 ea 02 c0 7d ea 03 c0 7c ea 04 c0")
    done = 0x150 + len(code)
    code += bytes.fromhex("af ea 00 c0 c3") + pack("<H", wait)
    data[0x150 : 0x150 + len(code)] = code
    for pc, target in ((0x41C9, hidden), (0x4201, done)):
        data[BASE + pc : BASE + pc + 3] = b"\xc3" + pack("<H", target)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m = gb.memory
    results = []
    try:
        gb.tick(120, False)
        assert m[0xC001] == 0xA5 and not m[0xC000]
        for i, (_, near, far, top, bottom, z, hi, lo) in enumerate(inputs):
            col = i % 20
            ptr = 0xA700 + 28 * col
            regs = bytes(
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
            m[0xFF70] = 2 + (i & 1)
            m[0xD000:0xD024] = GUARD
            m[0xD200:0xD224] = GUARD
            m[0xC1B1] = 255
            m[0xFFA0:0xFFB0] = regs
            m[0xD900 + near] = 96 + hi
            m[0xD900 + far] = 96 + lo
            m[3, ptr - 4 : ptr + 32] = GUARD
            m[0xC002] = 255
            m[0xC000] = 1
            for _ in range(3):
                gb.tick(1, False)
                if not m[0xC000]:
                    break
            assert not m[0xC000] and gb.register_file.SP == 0xCF00, (i, inputs[i])
            if m[0xC002] != 255:
                assert bytes(m[0xC002:0xC005]) == bytes((far, near, 0xD8))
            assert m[0xC1B1] == 255 and m[0xFF70] & 7 == 2 + (i & 1)
            assert m[0xD900 + near] == 96 + hi and m[0xD900 + far] == 96 + lo
            assert bytes(m[0xFFA1:0xFFB0]) == regs[1:]
            assert bytes(m[0xD000:0xD024]) == bytes(m[0xD200:0xD224]) == GUARD
            stop = m[0xFFA0]
            output = bytes(m[3, ptr - 4 : ptr + 32])
            assert top <= stop <= bottom
            assert (
                output[: 4 + top] == GUARD[: 4 + top]
                and output[4 + stop :] == GUARD[4 + stop :]
            )
            assert all(v < 16 for v in output[4 + top : 4 + stop])
            results.append((stop, m[0xFFA1], output[4:32]))
        return results
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    for pair, mat in zip(SECTORS, (0, 255, 192), strict=True):
        assert all(r[BASE + 0x4900 + i] == mat for r in (old, new) for i in pair)
    inputs = list(cases())
    reference, actual = (draw(rom, inputs) for rom in (old, new))
    counts = Counter()
    for i, (c, before, after) in enumerate(zip(inputs, reference, actual, strict=True)):
        assert before == after, (i, c, before, after)
        group, near, far, top, *_ = c
        counts[group, near, far, "paint" if before[0] > top else "hidden"] += 1
    assert sum(counts.values()) == len(inputs) and any(k[-1] == "paint" for k in counts)
    digest = sha256(new).hexdigest()
    rows = [
        dict(group=g, near=n, far=f, output=o, cases=num, bands=num * 28, sha256=digest)
        for (g, n, f, o), num in sorted(counts.items())
    ]
    save(path.parent / "upper-checks.csv", rows)
    print(len(inputs), "upper crossings matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?", default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
