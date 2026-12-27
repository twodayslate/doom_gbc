"""Exercise the cartridge floor clipper with controlled data and real actors.

The synthetic harness replaces only the test copy's startup with a caller.
The in-game pass hooks the call and return PCs without changing game state.
A different draw rate can change actor positions, so validate each against
its own live depth/support data and compare synthetic cases one for one.
"""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import mean

from pyboy import PyBoy

from bench98 import BEFORE, OUT, PIN
from clip98 import BANK, ENTRY, END, patch
from compile_relay import PAGE, checksum
from measure90 import VIEW_SHARED, camera
from verify_motion import ROUTES

STACK = 0xD000
CALL = 0x5BCF


def expected(first, last, z, support, counts, edges, floors):
    assert 0 <= first <= last < 20 and max(counts) <= 8
    return min(
        [112]
        + [
            edges[2 * i + 1]
            for col in range(first, last + 1)
            for i in range(8 * col, 8 * col + counts[col])
            if edges[2 * i] < z and floors[i] > support
        ]
    )


def cases():
    # Cover every inclusive interval, including the D2FF/D300 crossing.
    # Poison inactive records so overreads change the reference result.
    rng = Random(98)
    for first in range(20):
        for last in range(first, 20):
            for n in (0, 1, 8):
                counts = bytes([n] * 20)
                edges = bytearray(320)
                floors = bytearray([255] * 160)
                for col in range(20):
                    for k in range(n):
                        i = col * 8 + k
                        edges[2 * i : 2 * i + 2] = bytes((63, 111 - col * 4 - k))
                        floors[i] = 129
                yield first, last, 64, 128, counts, edges, floors
    # Strict depth and support inequalities, row zero, default 112,
    # unsigned extremes and all eight clip slots with a single winner.
    for col in (0, 7, 8, 19):
        for k in range(8):
            for depth in (126, 127, 128):
                for height in (127, 128, 129):
                    for row in (0, 1, 111, 112, 255):
                        i = col * 8 + k
                        edges = bytearray([255] * 320)
                        floors = bytearray(160)
                        edges[2 * i : 2 * i + 2] = bytes((depth, row))
                        floors[i] = height
                        yield col, col, 127, 128, bytes([8] * 20), edges, floors
    for i in range(512):
        lo, hi = sorted((rng.randrange(20), rng.randrange(20)))
        counts = bytes(rng.randrange(9) for _ in range(20))
        yield (
            lo,
            hi,
            i % 256,
            (i * 37) % 256,
            counts,
            rng.randbytes(320),
            rng.randbytes(160),
        )


def controlled(rom, inputs):
    image = bytearray(rom)
    image[0x100:0x104] = bytes.fromhex("c3500100")
    # Disable interrupts, set SP, select the actual actor ROM bank and
    # WRAM 5. Pass z on the stack, last in E and first in A as SDCC does.
    code = bytes.fromhex("f33100d03ef1ea00203e05e070")
    setup = 0x150 + len(code)
    code += bytes.fromhex("00fa08cef533fa0ace5ffa09cecded53")
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    image[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(image)), window="null", sound_emulated=False)
    m = gb.memory
    results = []
    errors = []
    start = 0

    def stamp(begin):
        nonlocal start
        if errors or len(results) >= len(inputs):
            return
        try:
            args = inputs[len(results)]
            first, last, z, support, counts, edges, floors = args
            assert gb.register_file.SP == STACK and m[0xFF70] & 7 == 5
            if begin:
                m[0xCE07:0xCE0B] = [support, z, first, last]
                m[7, 0xD3C0:0xD3D4] = counts
                m[7, 0xD280:0xD3C0] = edges
                m[7, 0xD540:0xD5E0] = floors
                start = gb._cycles()
            else:
                actual = gb.register_file.A
                assert actual == expected(*args), (
                    len(results),
                    actual,
                    expected(*args),
                )
                assert m[0xCE07] == support
                assert bytes(m[7, 0xD280:0xD3C0]) == edges
                assert bytes(m[7, 0xD3C0:0xD3D4]) == counts
                assert bytes(m[7, 0xD540:0xD5E0]) == floors
                results.append((actual, gb._cycles() - start))
        except Exception as exc:
            errors.append(exc)

    try:
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(120):
            gb.tick(20, False)
            if errors:
                raise errors[0]
            if len(results) == len(inputs):
                break
        assert len(results) == len(inputs)
        return results
    finally:
        gb.stop(save=False)


def gameplay(rom, route):
    pose, commands = ROUTES[route]
    c = camera(rom)
    results = []
    errors = []
    pending = []

    def stamp(begin):
        if errors:
            return
        try:
            r = gb.register_file
            assert m[0xFF70] & 7 == 5
            if begin:
                assert not pending
                row = expected(
                    r.A,
                    r.E,
                    m[r.SP],
                    m[0xCE07],
                    m[7, 0xD3C0:0xD3D4],
                    m[7, 0xD280:0xD3C0],
                    m[7, 0xD540:0xD5E0],
                )
                pending.append((row, r.SP, gb._cycles()))
            else:
                row, sp, t0 = pending.pop()
                assert r.A == row and r.SP == sp + 1, (route, row, r.A, sp, r.SP)
                results.append((row, gb._cycles() - t0))
        except Exception as exc:
            errors.append(exc)

    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory
        gb.hook_register(BANK, CALL, stamp, True)
        gb.hook_register(BANK, CALL + 3, stamp, False)
        for command, duration in commands:
            keys = command.split("+") if command else []
            for k in keys:
                gb.button_press(k)
            gb.tick(duration, False)
            for k in keys:
                gb.button_release(k)
        if errors:
            raise errors[0]
        assert m[0xC1A4] == 1 and results, route
        return results
    finally:
        c.gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Enable assertions to verify clipping")
    base = BEFORE.read_bytes()
    assert sha256(base).hexdigest() == PIN
    candidate = path.read_bytes()
    start = (BANK - 1) * PAGE
    span = slice(start + ENTRY, start + END)
    assert candidate[span] == patch(base)[span]
    inputs = list(cases())
    rows = []
    for name, rom in (("before", base), ("after", candidate)):
        for group in ("controlled", *ROUTES):
            if group == "controlled":
                result = controlled(rom, inputs)
                if name == "before":
                    reference = result
                else:
                    for (a, t), (b, u) in zip(reference, result, strict=True):
                        assert a == b and u < t, (a, b, t, u)
            else:
                result = gameplay(rom, group)
            heights, ticks = zip(*result)
            row = dict(
                build=name,
                group=group,
                calls=len(result),
                zero=heights.count(0),
                clipped=sum(0 < y < 112 for y in heights),
                full=heights.count(112),
                mean_cycles=round(mean(ticks), 2),
                max_cycles=max(ticks),
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
    with path.with_name("clip-checks.csv").open("w", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", nargs="?", type=Path, default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
