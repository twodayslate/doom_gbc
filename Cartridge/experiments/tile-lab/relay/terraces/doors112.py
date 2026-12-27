"""Experimental short ray reader for groups with no potential shutter."""

from functools import lru_cache
from pathlib import Path
from hashlib import sha256
from compile_relay import PAGE, checksum
from rgb102 import assemble
from verify96 import DOORS
from bench112 import PIN, BEFORE


@lru_cache(maxsize=1)
def region():
    rom = BEFORE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    codes, labels = assemble(Path(__file__))
    base = 19 * PAGE
    data = bytearray(rom)
    assert data[base + 0x4100 : base + 0x4104] == bytes.fromhex("78ea28d6")
    assert data[base + 0x4332 : base + 0x4336] == bytes.fromhex("06 b4 11 00")
    assert data[base + 0x435E : base + 0x4360] == bytes.fromhex("f6 80")
    data[base + 0x4100 : base + 0x4104] = bytes.fromhex("cd704400")
    assert set(data[base + 0x4400 : base + 0x4778]) == {255}
    for lo, hi in ((0x4470, labels["SelectEnd"]), (0x4432, labels["ShortEnd"])):
        data[base + lo : base + hi] = codes[lo:hi]
    # Each group contains up to 16 camera slots, each with 64 bearings.
    dirs = set()
    for a in range(base + 0x4800, base + 0x4800 + 37 * 23 * 2, 2):
        b, p = rom[a : a + 2]
        if not b:
            continue
        start = (b - 1) * PAGE + p * 256
        for k in range(0, 256, 4):
            bank, slot = rom[start + k : start + k + 2]
            if bank:
                dirs.add((bank, slot))
    assert len(dirs) == 6448
    flags = {}
    for b, s in sorted(dirs):
        key = base + 0x4400 + b * 8 + s // 16
        assert rom[key] == 255 and s < 128 and 31 <= b <= 110
        flags.setdefault(key, 0x11)
        for pos in range(b * PAGE + s * 128, b * PAGE + s * 128 + 128, 2):
            begin = (b - 1) * PAGE + int.from_bytes(rom[pos : pos + 2], "little")
            assert b * PAGE <= begin < (b + 1) * PAGE
            for i in range(1, 128, 2):
                sector = rom[begin + i]
                if sector >= 126:
                    break
                if sector in DOORS:
                    flags[key] = 6
                    break
            else:
                raise ValueError("bad ray")
    for a, v in flags.items():
        data[a] = v
    return bytes(data[base + 0x4100 : base + 0x4800])


def patch(rom):
    b = 19 * PAGE
    data = bytearray(rom)
    data[b + 0x4100 : b + 0x4800] = region()
    return checksum(data)
