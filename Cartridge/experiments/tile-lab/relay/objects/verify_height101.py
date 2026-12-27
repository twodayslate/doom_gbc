"""Check the bank 241 actor projection against the pinned ROM and a model.

Run the original code on both sides of the comparison. Only boot and
the continuation after height calculation are replaced in memory. Actor
locations, the caller frame, and the foot lookup are populated as in play.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack, pack_into, unpack_from

from pyboy import PyBoy

from bench101 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum

BANK, ENTRY, EXIT = 241, 0x576B, 0x5A31
BASE = (BANK - 1) * PAGE
SP = 0xCF00
SCALE = 0x401D


def cases():
    # Include all eight-bit kind codes, particularly the exceptional
    # minimum depths and the three eye adjustments at kinds 29..31.
    for kind in range(256):
        for z in (
            0,
            55,
            56,
            57,
            79,
            80,
            81,
            111,
            112,
            113,
            127,
            128,
            129,
            131,
            132,
            133,
            159,
            160,
            161,
            255,
            256,
            635,
            636,
            639,
            640,
            641,
            1024,
            32767,
            32768,
            65534,
            65535,
        ):
            for view, floor in ((0, 0), (-128, 127), (127, -128)):
                yield kind, z, view, floor
    # Kind 20 exposes every reachable lookup bin, including every
    # depth on both sides of each four-unit boundary after 128.
    for z in range(640):
        for view, floor in ((0, 0), (0, 1), (1, 0), (-4, 2), (-128, 127), (127, -128)):
            yield 20, z, view, floor
    # Cover every signed floor difference near, around bin seams, and far.
    for diff in range(-255, 256):
        view = diff // 2
        for z in (
            56,
            80,
            127,
            128,
            131,
            132,
            255,
            256,
            511,
            512,
            639,
            640,
            8191,
            32768,
            65535,
        ):
            yield 20, z, view, view - diff
    for kind in (29, 30, 31):
        for view, floor in ((0, -1), (0, 0), (-128, 127), (127, -128)):
            for z in (111, 112, 128, 639, 640, 65535):
                yield kind, z, view, floor


def project(kind, depth, view, floor, scale, lookup):
    if kind == 20:
        minimum = 56
    elif kind == 33:
        minimum = 80
    elif kind in (4, 27) or kind >= 32:
        minimum = 160
    else:
        minimum = 132 if kind < 6 else 112
    z = max(minimum, depth)
    eye = (view - floor) * 8 + 41 - (8 if 29 <= kind <= 31 else 0)
    precise = int(kind in (20, 27, 33))
    if z >= 640:
        # The far path explicitly casts z to int16_t before signed division.
        divisor = z if z < 32768 else z - 65536
        numerator = eye * 107
        quotient = abs(numerator) // abs(divisor)
        if (numerator < 0) != (divisor < 0):
            quotient = -quotient
        foot = 56 + quotient
        group = "far"
    else:
        index = z if z < 128 else 128 + ((z - 128) >> 2)
        if eye == 41:
            foot = lookup[index]
            group = "lookup"
        else:
            # Arithmetic shift rounds negative products down.
            foot = 56 + ((eye * scale[index]) >> 8)
            group = "scaled"
    return group, precise, z, eye, foot & 0xFFFF


def controlled(rom, scale, lookup):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    code = bytes.fromhex("f3 31 00 cf 3e 05 e0 70 3e f1 ea 00 20")
    setup = 0x150 + len(code)
    code += bytes.fromhex("00 c3") + pack("<H", ENTRY)
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    data[BASE + EXIT : BASE + EXIT + 3] = bytes([0xC3]) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    m = gb.memory
    counts, cycles = Counter(), Counter()
    tests = iter(enumerate(cases()))
    finished = False
    errors = []
    sample = None
    expected = None
    start = 0

    def stamp(enter):
        nonlocal sample, expected, finished, start
        if finished or errors:
            return
        try:
            assert gb.register_file.SP == SP
            if enter:
                sample = next(tests, None)
                if sample is None:
                    finished = True
                    return
                i, (kind, depth, view, floor) = sample
                if i == 0:
                    m[0xD800:0xD900] = lookup
                slot = i % 6
                v = 0xC208 + slot * 9
                x = (i * 53) % 224 - 32
                m[v : v + 9] = pack("<HHhBBb", i, depth, x, kind, i & 255, floor)
                m[0xC2D9] = view & 255
                frame = bytearray([(i * 101 + 37) & 255]) * 69
                pack_into("<HHB", frame, 24, v, depth, kind)
                pack_into("<HBH", frame, 43, v + 8, 1 << slot, v + 7)
                pack_into("<h", frame, 59, x)
                frame[68] = slot
                m[SP : SP + 69] = bytes(frame)

                group, precise, z, eye, foot = project(
                    kind, depth, view, floor, scale, lookup
                )
                pack_into("<hH", frame, 3, x, foot)
                pack_into("<H", frame, 11, z)
                frame[16:18] = bytes(2)
                pack_into("<BHh", frame, 50, precise, z, eye)
                expected = group, bytes(frame), v
                start = gb._cycles()
            else:
                group, frame, v = expected
                elapsed = gb._cycles() - start
                # SP+55..64 are compiler temporaries. All other bytes,
                # including the cached actor pointers, must survive.
                got = bytes(m[SP : SP + 69])
                if got[:55] != frame[:55] or got[65:] != frame[65:]:
                    raise AssertionError(
                        [
                            (i, a, b)
                            for i, (a, b) in enumerate(zip(frame, got, strict=True))
                            if not 55 <= i < 65 and a != b
                        ]
                    )
                assert (
                    m[v + 8] == sample[1][3] & 255 and m[0xC2D9] == sample[1][2] & 255
                )
                counts[group] += 1
                cycles[group] += elapsed
        except Exception as e:
            errors.append(e)

    try:
        gb.set_emulation_speed(0)
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(180):
            gb.tick(40, False)
            if errors:
                raise AssertionError(sample) from errors[0]
            if finished:
                assert bytes(m[0xD800:0xD900]) == lookup
                assert sum(counts.values()) == sum(1 for _ in cases())
                return counts, cycles
        raise AssertionError(("height tests timed out", sample))
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    scale = unpack_from("<256H", old, BASE + SCALE)
    lookup = bytes(208 if i < 29 else 56 + ((41 * s) >> 8) for i, s in enumerate(scale))
    n, before = controlled(old, scale, lookup)
    counts, after = controlled(new, scale, lookup)
    assert n == counts
    digest = sha256(new).hexdigest()
    with (path.parent / "height-checks.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            (
                "case",
                "samples",
                "before_ticks",
                "after_ticks",
                "before_sha256",
                "after_sha256",
            )
        )
        for group in ("lookup", "scaled", "far"):
            w.writerow(
                (
                    group,
                    n[group],
                    round(before[group] / n[group], 2),
                    round(after[group] / n[group], 2),
                    PIN,
                    digest,
                )
            )
    print(f"{sum(n.values())} actor height cases matched")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("candidate", nargs="?", type=Path, default=OUT / "both.gbc")
    run(a.parse_args().candidate)
