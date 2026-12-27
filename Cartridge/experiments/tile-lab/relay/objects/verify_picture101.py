"""Compare flat actor projection in a controlled bank 241 stack frame.

Install matching atlas entries, raw poses and both key mismatches at
every accelerated depth. Compare the full billboard, cache and guards.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack

from pyboy import PyBoy

from bench101 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum

SP = 0xCF00
BASE = 240 * PAGE
GROUPS = ("hit", "raw", "index", "size")
MASK = bytes((0xF1, 0x00, 0x19, 0x55, 0xAA, 0x7F, 0x36, 0xFF)) * 16


def controlled(rom):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    # Disable interrupts. Select rapid mode, WRAM5, ROM241 and its
    # GBDK bank shadow for the original banked call.
    code = bytes.fromhex("f3 31 00 cf 3e 05 e0 70 ea ff c2 3e f1 e0 90 ea 00 20")
    setup = 0x150 + len(code)
    code += bytes.fromhex("00 c3 54 5a")
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    data[BASE + 0x5A72 : BASE + 0x5A75] = bytes([0xC3]) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    m = gb.memory
    entries = [
        (z, kind, mode)
        for z in range(112, 912)
        for kind in (z % 6, 6 + z % 12)
        for mode in GROUPS
    ]
    results, errors = [], []
    cycles = Counter()
    t = 0

    def stamp(enter):
        nonlocal t
        if len(results) == len(entries) or errors:
            return
        z, kind, mode = entries[len(results)]
        try:
            assert gb.register_file.SP == SP
            if enter:
                pose = z // 6 % 6
                index = 6 * kind + pose if kind < 6 else 30 + kind
                slot = z if z < 128 else 96 + z // 4 if z < 640 else 216 + z // 16
                size = rom[239 * PAGE + 0x767B + slot]
                x = (z * 613) % 65536 - 32768
                y = (z * 619) % 65536 - 32768
                frame = bytearray([0x7B] * 69)
                frame[3:7] = pack("<hh", x, y)
                frame[11:13] = pack("<H", z)
                frame[16] = 0
                frame[28] = kind
                frame[46:48] = pack("<H", 0xC20F)
                m[SP : SP + 69] = frame
                m[0xC20F] = pose
                m[0xD700:0xD780] = MASK
                addr = 0xD700 + 8 * ((index ^ size) & 15)
                m[addr : addr + 8] = bytes(
                    (
                        index ^ (mode == "index"),
                        size ^ (mode == "size"),
                        1,
                        2,
                        3,
                        0 if mode == "raw" else (z % 255) + 1,
                        (z * 23) & 255,
                        (z * 31) & 255,
                    )
                )
                t = gb._cycles()
            else:
                cycles[mode] += gb._cycles() - t
                assert m[0xFF70] == 5 and m[0xFF90] == 241
                results.append(bytes(m[SP : SP + 69]) + bytes(m[0xD700:0xD780]))
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(100):
            gb.tick(40, False)
            if errors:
                raise AssertionError((len(results), entries[len(results)])) from errors[
                    0
                ]
            if len(results) == len(entries):
                return results, cycles
        raise AssertionError("Pose checks timed out")
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Use assertions for verification")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    original, before = controlled(old)
    revised, after = controlled(new)
    for i, (a, b) in enumerate(zip(original, revised, strict=True)):
        assert a == b, (i, [(k, x, y) for k, (x, y) in enumerate(zip(a, b)) if x != y])
    n = len(original) // len(GROUPS)
    with (path.parent / "picture-checks.csv").open("w", newline="") as f:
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
        for k in GROUPS:
            w.writerow(
                (
                    k,
                    n,
                    round(before[k] / n, 2),
                    round(after[k] / n, 2),
                    PIN,
                    sha256(new).hexdigest(),
                )
            )
    print(f"{len(original)} flat pose cases matched")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", nargs="?", type=Path, default=OUT / "both.gbc")
    run(p.parse_args().candidate)
