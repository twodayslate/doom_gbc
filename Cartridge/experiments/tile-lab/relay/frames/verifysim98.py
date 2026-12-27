"""Exercise the four simulation edits in real ROM code on controlled WRAM.

In a temporary image, call the unchanged function bodies at the patch
addresses. Redirect only their continuations back to the test caller.
Compare all outputs consumed downstream to the original and to a model.
"""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import mean
from struct import pack
from pyboy import PyBoy

from bench98 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum
from sim98 import PATCHES, patch

STACK = 0xCF00
SHOTS = tuple(0xDDE0 + 8 * i if i < 6 else 0xDD00 + 8 * (i - 6) for i in range(16))


def shots(which):
    rng = Random(98)
    if which == "ViewShot":
        for i, p in enumerate(SHOTS):
            for count in (0, 1, 96, 250, 255, 384):
                for state in (0, 1, 255):
                    yield count, i, p, state
    else:
        for sticky in (0, 128):
            for mask in [
                0,
                65535,
                *(1 << i for i in range(16)),
                *(rng.randrange(65536) for _ in range(512)),
            ]:
                slots = [
                    (
                        rng.choice((29, 30, 31, 32, 40, 41, 42, 255)),
                        rng.choice((1, 128, 255)) if mask >> i & 1 else 0,
                    )
                    for i in range(16)
                ]
                yield sticky | 63, slots


def actors():
    rng = Random(98)
    for page in range(16):
        for mode in (0, 4, 5, 9):
            for count in (0, 1, 16, 96, 97, 145):
                ids = rng.sample(range(384), count)
                boundary = (
                    -1025,
                    -1024,
                    -1023,
                    -129,
                    -128,
                    -1,
                    0,
                    1,
                    127,
                    128,
                    1022,
                    1023,
                    1024,
                )
                rows = [
                    (
                        rng.choice(boundary),
                        rng.choice(boundary),
                        rng.choice((0, 5, 6, 9, 10, 11, 12, 13, 20, 255)),
                        rng.choice((0, 1, 127, 128, 255)),
                    )
                    for _ in ids
                ]
                yield page, mode, ids, rows
        for count in (96, 97, 144):
            yield page, 9, list(range(count)), [(0, 0, 0, 1)] * count


def begin(which, item, m, bins):
    if which == "Select":
        page, mode, ids, rows = item
        m[0xC2FF] = mode
        m[0xC182:0xC186] = pack("<HH", 2048, 257)
        m[0xDDC0:0xDDC4] = pack("<HH", 0xD900 + 2 * len(ids), 0x5D87 + 256 * page)
        if ids:
            m[0xD900 : 0xD900 + 2 * len(ids)] = pack(f"<{len(ids)}H", *ids)
        m[0xDC00:0xDCC1] = b"\xaa" * 193
        keep = []
        for i, (x, y, k, s) in zip(ids, rows, strict=True):
            p = 0xD000 + 6 * i
            m[p : p + 6] = pack("<HHBB", 2048 + x, (257 + y) % 65536, k, s)
            if not (-1024 <= x < 1024 and -1024 <= y < 1024):
                continue
            flags = bins[page * 256 + (x // 128 + 8) + 16 * (y // 128 + 8)]
            if not flags:
                continue
            if mode >= 5 and not ((k < 6 and s) or 10 <= k <= 12):
                if k == 20:
                    if s >= 128 or not flags & 4:
                        continue
                elif not flags & 2:
                    continue
            keep.append(i)
        return min(97, len(keep)), pack(
            f"<{min(96, len(keep))}H", *keep[:96]
        ) + b"\xaa" * (193 - 2 * min(96, len(keep)))
    if which == "ViewShot":
        count, i, p, state = item
        m[STACK + 5 : STACK + 7] = pack("<H", count)
        m[STACK + 32 : STACK + 34] = pack("<H", count + i)
        m[p + 5] = state
        return (1, pack("<HH", i | 0x8000, p)) if state else (0, b"")
    live, slots = item
    m[0xCCF7] = live
    valid = []
    for i, (p, (k, s)) in enumerate(zip(SHOTS, slots, strict=True)):
        m[p + 4 : p + 6] = bytes((k, s))
        if s and k < 41:
            valid.append(i)
    if which == "List":
        m[STACK : STACK + 16] = b"\xaa" * 16
        return len(valid), bytes(valid).ljust(16, b"\xaa")
    return (live & 128) | bool(valid)


def end(which, m, regs):
    assert regs.SP == STACK and m[0xFF70] & 7 == 4
    if which == "Select":
        return regs.B * 256 + regs.C, bytes(m[0xDC00:0xDCC1])
    if which == "ViewShot":
        return (1, bytes(m[STACK + 9 : STACK + 13])) if regs.A else (0, b"")
    if which == "List":
        return regs.C, bytes(m[STACK : STACK + 16])
    return m[0xCCF7]


def controlled(rom, entry, cases):
    name, _, bank, pc, stop, _ = entry
    image = bytearray(rom)
    image[0x100:0x104] = bytes.fromhex("c3500100")
    code = (
        bytes.fromhex("f33100cf3e04e0703e") + bytes((bank,)) + bytes.fromhex("ea0020")
    )
    setup = 0x150 + len(code)
    code += (
        bytes.fromhex("001100d9")
        + bytes((0xCD if name == "Select" else 0xC3,))
        + pack("<H", pc)
    )
    done = 0x150 + len(code)
    code += bytes((0, 0x18, (setup - done - 3) % 256))
    image[0x150 : 0x150 + len(code)] = code
    if name != "Select":
        for dest in [stop, 0x5CCA] if name == "ViewShot" else [stop]:
            p = (bank - 1) * PAGE + dest
            image[p : p + 5] = bytes([0x3E, int(dest == stop), 0xC3]) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(image)), window="null", sound_emulated=False)
    bins = rom[246 * PAGE + 0x5D87 : 246 * PAGE + 0x6D87]
    results = []
    errors = []
    start = expected = None

    def stamp(enter):
        nonlocal start, expected
        if errors or len(results) >= len(cases):
            return
        try:
            if enter:
                expected = begin(name, cases[len(results)], gb.memory, bins)
                start = gb._cycles()
            else:
                got = end(name, gb.memory, gb.register_file)
                assert got == expected, (name, len(results), got, expected)
                results.append((got, gb._cycles() - start))
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(120):
            gb.tick(20, False)
            if errors:
                raise errors[0]
            if len(results) == len(cases):
                break
        assert len(results) == len(cases)
        return results
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Use enabled assertions")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    expected = patch(old)
    rows = []
    for entry in PATCHES:
        name, _, bank, a, b, _ = entry
        start = (bank - 1) * PAGE
        assert new[start + a : start + b] == expected[start + a : start + b]
        cases = list(actors() if name == "Select" else shots(name))
        ref = controlled(old, entry, cases)
        trial = controlled(new, entry, cases)
        assert [v for v, t in ref] == [v for v, t in trial]
        for build, rom, values in (("before", old, ref), ("after", new, trial)):
            ticks = [t for _, t in values]
            row = dict(
                build=build,
                group=name,
                cases=len(ticks),
                mean_cycles=round(mean(ticks), 2),
                max_cycles=max(ticks),
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
    with path.with_name("sim-checks.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, nargs="?", default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
