"""Run the striped helper and the terminal painter on the emulated SM83.

The harness substitutes a return for the shared column exit and calls the
actual bank 115 routines. It compares every byte around the painted window.
No patched image is written to disk.
"""

from collections import Counter
from contextlib import contextmanager
import csv
from hashlib import sha256
import io
from unittest.mock import patch

from pyboy import PyBoy

from bench96 import BEFORE, OUT, PIN
from compile_relay import PAGE
import verify95

WALL = (0x14, 0x15, 0x34, 0x35, 0x45, 0x54)
GUARD = bytes(0x80 | i for i in range(128))
BOOT = """
SECTION "Boot", ROM0[$0100]
    jp $0150
SECTION "Probe", ROM0[$0150]
    di
    ld sp,$fffe
    ld a,115
    ld [$2000],a
    xor a
    ld [$c000],a
    ld a,$a5
    ld [$c001],a
Wait:
    ld a,[$c000]
    and a
    jr z,Wait
    ld d,a
    ldh a,[$ffab]
    ld c,a
    ldh a,[$ffa0]
    ld b,a
    dec d
    jr z,.terminal
    ld e,a
    ldh a,[$ffa9]
    add e
    ld l,a
    ld a,$c1
    adc 0
    ld h,a
    ldh a,[$ffa1]
    sub b
    ld b,a
    ld a,c
    call $5690
    jr .done
.terminal
    ldh a,[$ffa1]
    sub b
    call TERMINAL
.done
    xor a
    ld [$c000],a
    jr Wait
    ASSERT @ <= $01b0
"""


@contextmanager
def worker(rom, terminal):
    with patch.object(verify95, "BOOT", BOOT.replace("TERMINAL", terminal)):
        boot = verify95.shim()
    data = bytearray(rom)
    for start, stop in ((0x100, 0x103), (0x150, 0x1B0)):
        data[start:stop] = boot[start:stop]
    data[114 * PAGE + 0x446E] = 0xC9
    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=False)
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 0xA5

        def run(group, base, row, size, ink, height, depth):
            m[0xC1C0:0xC240] = GUARD
            m[0xFFA0:0xFFA5] = bytes((row, row + size, 64, depth, 0))
            m[0xD800] = height + 64
            m[0xFFA9:0xFFAC] = bytes((base, 0xC1, ink))
            m[0xC000] = 2 if group == "pair" else 1
            gb.tick(1, False)
            if m[0xC000]:
                gb.tick(1, False)
            assert not m[0xC000] and gb.register_file.SP == 0xFFFE
            return bytes(m[0xC1C0:0xC240])

        yield run
    finally:
        gb.stop(save=False)


def cases():
    for row in range(28):
        for n in range(1, 29 - row):
            # Two even bases. The second spans the C1FF/C200 boundary.
            for base in (0xD0, 0xF0):
                for ink in (*WALL, 0xC0):
                    yield "pair", base, row, n, ink, 14, 30
                for ink in WALL:
                    yield "terminal", base, row, n, ink, 14, 30
                for ink in (4, 5):
                    yield "solid", base, row, n, ink, 14, (row * 28 + n) % 128
    for height in (-1, *range(33)):
        for depth in range(128):
            yield "trim", 0xF0, 0, 28, 4 + (depth % 2), height, depth


def main():
    if not __debug__:
        raise RuntimeError("Tests require assertions")
    old, new = BEFORE.read_bytes(), (OUT / "both.gbc").read_bytes()
    assert sha256(old).hexdigest() == PIN
    counts = Counter()
    with worker(old, "$555a") as original, worker(new, "$4d00") as trial:
        for key in cases():
            ref = original(*key)
            actual = trial(*key)
            group, base, row, size, *_ = key
            lo = base - 0xC0 + row
            hi = lo + size
            assert ref[:lo] == GUARD[:lo] and ref[hi:] == GUARD[hi:], key
            assert max(ref[lo:hi]) < 16, key
            assert ref == actual, (key, ref[lo:hi], actual[lo:hi])
            counts[group, lo < 64 < hi] += 1
    with (OUT / "paint-check.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            (
                "group",
                "crosses_page",
                "cases",
                "compared_bytes",
                "before_sha256",
                "after_sha256",
            )
        )
        digest = sha256(new).hexdigest()
        for (group, cross), n in sorted(counts.items()):
            writer.writerow((group, int(cross), n, len(GUARD) * n, PIN, digest))
    print("Paint parity", sum(counts.values()), "cases", dict(counts))


if __name__ == "__main__":
    main()
