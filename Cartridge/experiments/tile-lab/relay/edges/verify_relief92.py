"""Run both relief routines on the emulated CPU with identical input panels."""

from collections import Counter
from functools import lru_cache
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from pyboy import PyBoy

from check92 import PREVIOUS, DEFAULT

# The test replaces startup in memory. The MBC5 switch selects the cartridge's
# actual relief code, including its sky pass, floor phases and contour table.
BOOT = """
SECTION "Boot", ROM0[$0100]
    jp $0150
SECTION "Probe", ROM0[$0150]
    di
    ld sp,$fffe
    ld a,236
    ld [$2000],a
    xor a
    ld [$c000],a
    ld a,$a5
    ld [$c001],a
Wait:
    ld a,[$c000]
    and a
    jr z,Wait
    ld a,[$c002]
    ld e,a
    ld a,[$c003]
    ld d,a
    call $602f
    xor a
    ld [$c000],a
    jr Wait
    ASSERT @ <= $0190
"""


@lru_cache(maxsize=1)
def shim():
    with TemporaryDirectory() as tmp:
        subprocess.run(
            ["rgbasm", "-Werror", "-o", "boot.o", "-"],
            input=BOOT.encode(),
            cwd=tmp,
            check=True,
        )
        subprocess.run(["rgblink", "-o", "boot.bin", "boot.o"], cwd=tmp, check=True)
        return (Path(tmp) / "boot.bin").read_bytes()


def panels():
    rng = np.random.default_rng(92)
    for kind in (
        "plain",
        "dry",
        "wet",
        "mixed",
        "long",
        "markers",
        "boundary",
        "noise",
    ):
        for n in range(32):
            data = rng.integers(256, size=(33, 32), dtype=np.uint8)
            # Give the sky pass some 148s. Keep the non-visible padding random.
            data[:2, :20:2] = 148
            floor = data[8:14, :20]
            if kind in ("plain", "dry", "wet"):
                floor[:] = {"plain": 148, "dry": 144, "wet": 147}[kind]
            elif kind == "mixed":
                floor[:] = rng.choice([142, 144, 145, 146, 147, 148], size=floor.shape)
            elif kind == "long":
                floor[:] = rng.choice([144, 147, 148], size=(6, 1))
                floor[:, n % 20 :] = (144, 147)[n % 2]
            elif kind == "markers":
                floor[:] = 142
                floor[n % 6 :, n % 20] = 144 + n % 5
            elif kind == "boundary":
                floor[:] = (144, 147)[n % 2]
                floor[:, [0, 9, 10, 19]] = rng.integers(144, 149, size=(6, 4))
                # Match the right and bottom padding to the last visible cell.
                data[8:14, 20] = floor[:, -1]
                data[14, :20] = floor[-1]
            yield (kind, n), data.tobytes()


def exercise(path, cases):
    data = bytearray(path.read_bytes())
    for start, end in ((0x100, 0x103), (0x150, 0x190)):
        data[start:end] = shim()[start:end]
    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=False)
    m = gb.memory
    output = {}
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        assert m[0xC001] == 0xA5 and m[0xC000] == 0
        for (kind, n), panel in cases:
            m[0xFF70] = 2 + n % 2
            for phase in range(4):
                key = kind, n, phase
                m[0xD000:0xD420] = panel
                m[0xC002:0xC004] = (0x59CB + 192 * phase).to_bytes(2, "little")
                m[0xC000] = 1
                for _ in range(8):
                    gb.tick(1, False)
                    if not m[0xC000]:
                        break
                assert m[0xC000] == 0 and gb.register_file.SP == 0xFFFE, (
                    "timeout",
                    key,
                )
                output[key] = bytes(m[0xD000:0xD420])
    finally:
        gb.stop(save=False)
    return output


def run(path=DEFAULT):
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    cases = list(panels())
    ref, actual = (exercise(p, cases) for p in (PREVIOUS, path))
    # Guard against an idle probe passing by comparing two unchanged inputs.
    # Dry and wet rows remember different southern edges at every column.
    assert ref["dry", 0, 0][0x400:0x414] == bytes(range(192, 212))
    assert ref["wet", 0, 0][0x400:0x414] == bytes(range(193, 213))
    assert ref["plain", 0, 0][0x100:0x1C0] != ref["plain", 0, 1][0x100:0x1C0]
    totals = Counter()
    for key, expected in ref.items():
        if actual[key] != expected:
            offset = next(
                i for i, (a, b) in enumerate(zip(expected, actual[key])) if a != b
            )
            raise AssertionError(
                (key, hex(0xD000 + offset), expected[offset], actual[key][offset])
            )
        totals[key[0]] += 1
    print("relief checks", dict(totals), len(ref) * 0x420, "identical bytes")


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
