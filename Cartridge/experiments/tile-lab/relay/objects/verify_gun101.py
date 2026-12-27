"""Replay weapon pose misses, cached layouts, page swaps and sway on real CGB code.

Use the pinned cartridge's directory to validate the projection, then compare
all OAM and staging bytes with v100 after every invocation. Cache pages and OAM
persist between calls in a sequence, including the fully lowered poses.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack, unpack_from

from pyboy import PyBoy

from bench101 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum

SP = 0xCF00
BASE = 240 * PAGE
ENTRY, EXIT = 0x6300, 0x648E
# Last travel offsets from weapon_travel.inc. Some IDs share pose data.
LOWER = (17, 31, 24, 23, 21, 49)
GUARD = bytes(range(256)) * 3


def directory(rom):
    entries = []
    for pose in range(48):
        bank, addr = unpack_from("<BH", rom, 0x55A1 + pose * 3)
        # In this directory a zero low byte denotes MBC5 bank 256.
        assert bank == 0 and 0x4000 <= addr < 0x8000
        ptr = 255 * PAGE + addr
        n = rom[ptr]
        assert 1 <= n <= 20 and addr + 3 + 37 * n <= 0x8000
        entries.append(
            tuple(unpack_from("<bbBB", rom, ptr + 3 + 33 * n + 4 * i) for i in range(n))
        )
    return entries


def cases():
    for gun in range(48):
        for drop in (0, 1, 2, 3, 4, 16, LOWER[gun // 8]):
            for page in (0, 1):
                # The first miss loads the other slot. Keep the live memory
                # across calls so repeated offsets must never accumulate.
                yield "cold", gun, drop, -1, page
                yield "same", gun, drop, -1, page
                yield "sway", gun, drop, 2, page
                yield "same", gun, drop, 2, page
                yield "sway", gun, drop, 0, page
                yield "drop", gun, int(not drop), 0, 1 - page
                yield "switch", gun, drop, 0, page
                yield "pose", (gun + 8) % 48, drop, 1, 1 - page
                yield "switch", gun, drop, -2, page
                yield "same", gun, drop, -2, page


def state(m):
    return (
        bytes(m[0xC000:0xC0A1]),
        bytes(m[0xC240:0xC244]),
        bytes((m[0xC24F], m[0xC273], m[0xC282])),
        bytes(m[1, 0xD000:0xD281]),
        bytes(m[0xD600:0xD782]),
        bytes(m[0xD900:0xDA82]),
        bytes(m[0xDA85:0xDA8A]),
        bytes(m[0xDD58:0xDD5D]),
        bytes(m[SP + 41 : SP + 43]),
    )


def controlled(rom, entries, reference=None):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    # Clear IE because the original MBC5 high-bank copier reenables IME.
    # Keep FF90 in sync with the physical register for banked calls.
    code = bytes.fromhex("f3 af ea ff ff 31 00 cf 3e 05 e0 70 3e f1 e0 90 ea 00 20")
    setup = 0x150 + len(code)
    code += bytes.fromhex("00 c3") + pack("<H", ENTRY)
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    data[BASE + EXIT : BASE + EXIT + 3] = bytes([0xC3]) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    m = gb.memory
    tests = iter(enumerate(cases()))
    results = []
    ticks, counts = Counter(), Counter()
    errors = []
    finished = False
    sample = None
    start = 0

    def stamp(enter):
        nonlocal sample, start, finished
        if errors or finished:
            return
        try:
            assert gb.register_file.SP == SP
            assert m[0xFF70] & 7 == 5 and m[0xFF90] == 241
            if enter:
                sample = next(tests, None)
                if sample is None:
                    finished = True
                    return
                i, (case, gun, drop, sway, page) = sample
                if case == "cold":
                    m[0xC000:0xC0A1] = GUARD[:161]
                    m[0xC240:0xC244] = GUARD[:4]
                    m[0xC24F] = 255
                    m[0xC282] = 48 if page else 0
                    m[1, 0xD000:0xD281] = GUARD[:641]
                    m[0xD600:0xD782] = GUARD[:386]
                    m[0xD900:0xDA82] = GUARD[:386]
                    m[0xDA85:0xDA8A] = bytes([255, 255, 0, 255, 255])
                    m[0xDD58:0xDD5D] = GUARD[:5]
                m[0xC273] = 0
                m[SP : SP + 77] = bytes([0xAE]) * 77
                m[SP + 41] = i & 1
                m[SP + 63 : SP + 66] = pack("<BBb", gun, drop, sway)
                start = gb._cycles()
                return

            i, (case, gun, drop, sway, page) = sample
            elapsed = gb._cycles() - start
            dest = 0 if page else 48
            strips = entries[gun]
            pixels = bytearray()
            for x, y, tile, attr in strips:
                y += 112 + drop
                if y < 128:
                    pixels.extend((y, x + 80 + sway, tile + dest, attr))
            used = len(pixels) // 4
            assert m[SP + 41] == i & 1 and m[SP + 42] == used
            assert m[0xC24F] == gun and m[0xC282] == dest
            assert m[0xDA85 + page] == gun and m[0xDA88 + page] == drop
            assert m[0xDA87] == sway & 255
            assert m[0xC273] == (
                2 * len(strips) if used and case in ("cold", "drop", "pose") else 0
            )
            snap = state(m)
            assert snap[0][: len(pixels)] == pixels
            if reference is None:
                results.append(snap)
            elif snap != reference[i]:
                for part, (a, b) in enumerate(zip(reference[i], snap, strict=True)):
                    if a != b:
                        offset = next(
                            k
                            for k, (v, w) in enumerate(zip(a, b, strict=True))
                            if v != w
                        )
                        raise AssertionError((part, offset, a[offset], b[offset]))
            ticks[case] += elapsed
            counts[case] += 1
        except Exception as exc:
            errors.append(exc)

    try:
        gb.set_emulation_speed(0)
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(200):
            gb.tick(40, False)
            if errors:
                raise AssertionError(sample) from errors[0]
            if finished:
                assert sum(counts.values()) == 48 * 7 * 2 * 10
                return counts, ticks, results
        raise AssertionError(("weapon check timed out", sample))
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Enable assertions to check weapons")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    entries = directory(old)
    n, before, reference = controlled(old, entries)
    counts, after, _ = controlled(new, entries, reference)
    assert n == counts
    digest = sha256(new).hexdigest()
    with (path.parent / "gun-checks.csv").open("w", newline="") as f:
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
        for group in counts:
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
    print(f"{sum(n.values())} weapon cases matched")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("candidate", nargs="?", type=Path, default=OUT / "both.gbc")
    run(a.parse_args().candidate)
