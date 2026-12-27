"""Exercise the bank 241 scan on the real CPU with synthetic stack frames.

The fresh path covers every 16-bit screen position once. For each of the
six actor slots, repeat every visible x with a cold cache, a hit and nine
separate actor mismatches. Check the branch and every live stack local.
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
from scan101 import BANK, ENTRY

SP = 0xCF00
RETURNS = (0x5ECB, 0x56E4, 0x5D17)
CATEGORIES = ("offscreen", "fresh", "cold", "hit", "mismatch")


def cases():
    for x in range(-32768, 32768):
        yield x, x % 6, -3
    for i in range(6):
        for x in range(-32, 192):
            for mismatch in range(-2, 9):
                yield x, i, mismatch


def controlled(rom):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    # Disable interrupts and map the actor ROM and WRAM pages.
    code = bytes.fromhex("f3 31 00 cf 3e 05 e0 70 3e f1 ea 00 20")
    setup = 0x150 + len(code)
    code += bytes.fromhex("00 f8 42 c3") + pack("<H", ENTRY)
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    for index, target in enumerate(RETURNS):
        p = (BANK - 1) * PAGE + target
        data[p : p + 5] = bytes((0x3E, index, 0xC3)) + pack("<H", done)
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    m = gb.memory
    counts, cycles = Counter(), Counter()
    inputs = iter(cases())
    finished = False
    errors = []
    start = 0
    expected = None

    def stamp(enter):
        nonlocal expected, finished, start
        if errors or finished:
            return
        try:
            assert gb.register_file.SP == SP
            if enter:
                sample = next(inputs, None)
                if sample is None:
                    finished = True
                    return
                x, i, state = sample
                v = 0xC208 + 9 * i
                q = 0xDB80 + 9 * i
                actor = pack(
                    "<HHhBBB",
                    0x118 + i,
                    (x * 41 + i) & 65535,
                    x,
                    i + 19,
                    i + 5,
                    x & 255,
                )
                m[v : v + 9] = actor
                m[SP + 68] = i
                m[SP + 65] = int(state != -3)
                m[SP + 23] = 0xFF ^ ((1 << i) if state == -2 else 0)
                if not -32 <= x < 192:
                    expected = (0, 0, ())
                else:
                    frame = pack("<H", v) + actor[2:4] + actor[6:7]
                    live = [
                        (24, frame),
                        (43, pack("<H", v + 8)),
                        (46, pack("<H", v + 7)),
                    ]
                    if state != -3:
                        cached = bytearray(actor)
                        if state >= 0:
                            cached[state] ^= 1
                        former = 0xDDA0 + 9 * i
                        m[former : former + 9] = bytes(cached)
                        pointers = pack("<7H", q, *(q + j for j in range(3, 9)))
                        live.extend([(29, pointers), (45, bytes([1 << i]))])
                    if state == -1:
                        payload = bytes(
                            (1, i + 2, 3, x & 255, (i + 55), i + 1, 3, 4, x & 127)
                        )
                        m[q : q + 9] = payload
                        m[0xDDDA] = 0
                        live.extend(
                            [
                                (0, payload[:3] + pack("<hH", (x & 255) - 32, i + 55)),
                                (11, actor[2:4] + payload[5:7]),
                                (17, bytes([int(payload[8] < 112)])),
                                (21, payload[7:8]),
                                (0xCE09 - SP, payload[8:9]),
                                (0xDDDA - SP, bytes([1 << i])),
                                (0xCE07 - SP, bytes([(x + 128) & 255])),
                            ]
                        )
                    else:
                        live.extend([(59, actor[4:6]), (63, actor[4:6])])
                    expected = (min(state + 4, 4), 2 if state == -1 else 1, live)
                start = gb._cycles()
            else:
                category, branch, live = expected
                assert gb.register_file.A == branch, (gb.register_file.A, branch)
                for offset, value in live:
                    assert bytes(m[SP + offset : SP + offset + len(value)]) == value, (
                        offset,
                        value,
                    )
                counts[category] += 1
                cycles[category] += gb._cycles() - start
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(100):
            gb.tick(40, False)
            if errors:
                raise AssertionError((sum(counts.values()), expected)) from errors[0]
            if finished:
                assert sum(counts.values()) == 65536 + 224 * 6 * 11
                return counts, cycles
        raise AssertionError("Scan checks timed out")
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Use assertions for verification")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    counts, before = controlled(old)
    n, after = controlled(new)
    assert counts == n
    with (path.parent / "scan-checks.csv").open("w", newline="") as f:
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
        for i, label in enumerate(CATEGORIES):
            w.writerow(
                (
                    label,
                    n[i],
                    round(before[i] / n[i], 2),
                    round(after[i] / n[i], 2),
                    PIN,
                    sha256(new).hexdigest(),
                )
            )
    print(f"{sum(n.values())} actor scan cases matched")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("candidate", nargs="?", type=Path, default=OUT / "both.gbc")
    run(a.parse_args().candidate)
