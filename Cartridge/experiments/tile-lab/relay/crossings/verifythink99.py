"""Test exact sight apertures using the cartridge DDA and a signed Python model."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import mean
from struct import pack, unpack

from pyboy import PyBoy

from bench99 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum
from think99 import BANK, ENTRY, END, patch
from measure90 import VIEW_SHARED, camera, measure
from compare_single import ROUTES

STACK = 0xCF00
SECTORS = (0, 31, 32, 65, 92, 128, 161, 192)


def cases():
    rng = Random(899)
    for n in range(1, 65):
        for i in sorted({1, n, max(1, n // 2)}):
            for a, b in (
                ((-128, 127), (125, 126)),
                ((-3, 9), (0, 7)),
                ((-12, 22), (-12, 22)),
                ((3, 9), (-12, 2)),
                ((0, 10), (-2, 7)),
                ((-125, -98), (-126, -99)),
            ):
                yield (a, b), [0] * (i - 1) + [1] * (n + 1 - i)
        yield ((0, 10),), [0] * (n - 1) + [255]
        for _ in range(8):
            sectors = [(rng.randrange(-20, 4), rng.randrange(4, 22)) for _ in SECTORS]
            path = [rng.randrange(8) for _ in range(n)]
            yield sectors, path


def model(sectors, path, eye, lower, upper):
    n = len(path)

    def slope(height):
        value = (height * 8 - eye) * n
        q = abs(value) // i
        if value < 0:
            q = -q
        return ((q + 32768) % 65536) - 32768

    prev = 0
    for i, sector in enumerate(path, 1):
        if prev == sector:
            continue
        if sector == 255:
            return 0, i, lower, upper
        a, b = sectors[prev], sectors[sector]
        floor, ceil = max(a[0], b[0]), min(a[1], b[1])
        if floor >= ceil:
            return 0, i, lower, upper
        if a[0] != b[0]:
            lower = max(lower, slope(floor))
        if a[1] != b[1]:
            upper = min(upper, slope(ceil))
        if lower >= upper:
            return 0, i, lower, upper
        prev = sector
    return 1, n, lower, upper


def prepare(m, sectors, path):
    n = len(path)
    eye = sectors[0][0] * 8 + 42
    lower = sectors[path[-1] if path[-1] != 255 else 0][0] * 8 - eye
    m[STACK + 8 : STACK + 15] = pack("<Bhhh", n, eye, lower, lower + 56)
    m[STACK + 32] = SECTORS[0]
    for index, (floor, ceil) in zip(SECTORS, sectors):
        addr = 0xC500 + index * 8
        m[addr : addr + 2] = pack("<bb", floor, ceil)
    # The native DDA advances by (16*n-1)/n. Its ith sample is at
    # offset 16*i-1, so exactly one sample visits each requested cell.
    m[0xB1F0:0xB1F4] = pack("<HH", 1024, 2048)
    m[0xA000 : 0xA000 + n] = [SECTORS[i] if i != 255 else 255 for i in path]
    m[0xC0C0:0xC0CC] = pack("<HbBBHbBBBB", 1024, 15, 0, n - 1, 2048, 0, 0, 0, 0, n)
    return model(sectors, path, eye, lower, lower + 56)


def controlled(rom, inputs):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    code = bytes.fromhex("f3 31 00 cf 3e 0a ea 00 00 af ea 00 40 3e ee ea 00 20")
    setup = 0x150 + len(code)
    code += bytes([0, 0xC3]) + pack("<H", ENTRY)
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    pos = (BANK - 1) * PAGE + END
    data[pos : pos + 3] = bytes([0xC3]) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    results = []
    errors = []
    expected = start = None
    m = gb.memory

    def stamp(enter):
        nonlocal expected, start
        if errors or len(results) >= len(inputs):
            return
        try:
            assert gb.register_file.SP == STACK
            if enter:
                expected = prepare(m, *inputs[len(results)])
                start = gb._cycles()
            else:
                got = (
                    gb.register_file.A,
                    m[0xC0CA],
                    *unpack("<hh", bytes(m[STACK + 11 : STACK + 15])),
                )
                assert got == expected, (
                    len(results),
                    got,
                    expected,
                    inputs[len(results)],
                )
                results.append((got[0], gb._cycles() - start))
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(300):
            gb.tick(30, False)
            if errors:
                raise errors[0]
            if len(results) == len(inputs):
                break
        assert len(results) == len(inputs), len(results)
        return results
    finally:
        gb.stop(save=False)


def live(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    results = []
    start = None

    def stamp(enter):
        nonlocal start
        if enter:
            start = gb._cycles()
        elif start is not None:
            results.append((gb.register_file.A, gb._cycles() - start))
            start = None

    try:
        gb = c.view(*pose, VIEW_SHARED)
        gb.hook_register(BANK, 0x4B97, stamp, True)
        gb.hook_register(BANK, END, stamp, False)
        d = measure(gb, buttons, n)
        assert not d["overflow"] and d["end_mode"] == 1 and results
        return results
    finally:
        c.gb.stop(save=False)


def run(path):
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    base = (BANK - 1) * PAGE
    region = slice(base + ENTRY, base + END)
    assert new[region] == patch(old)[region]
    inputs = list(cases())
    rows = []
    for name, rom in (("before", old), ("after", new)):
        for group in ("controlled", "walkway-offset", "combat-offset"):
            result = (
                controlled(rom, inputs) if group == "controlled" else live(rom, group)
            )
            visible, times = zip(*result)
            row = dict(
                build=name,
                group=group,
                calls=len(times),
                visible=sum(visible),
                mean_cycles=round(mean(times), 2),
                max_cycles=max(times),
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
    with path.with_name("think-checks.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?", default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
