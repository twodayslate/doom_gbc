"""Link new floor projection paths into the v111 native cartridge."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import build111
from bench112 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble

DEADLINE, EXTRA, POLL, VIEW = 102, 76, 114, 104
BASE = 114 * PAGE
SELECT = "d"
GRID, LOOKUP = 127, 103


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_name("terraces112.asm"))


def ramps(data):
    # 44 floor strips of 16 bands each. The latter 22 consist of a
    # prefix of color 6 followed by color 9. Share all their suffixes.
    b = BASE
    table = memoryview(data)[b : b + 2 * PAGE]
    old = bytes(table[0x49A0:0x4C60])
    assert set(table[0x5980 : 0x5980 + 85]) == {0, 22, 138, 140}
    strip = bytes([6]) * 16 + bytes([9]) * 16
    table[0x4B58:0x4B78] = strip
    for i in range(44):
        row = old[16 * i : 16 * i + 16]
        start = 0x49A0 + i * 16 if i < 22 else 0x4B58 + strip.index(row)
        # Only the low byte changes on the SM83 copy loop.
        assert (start & 255) <= 240 and table[start : start + 16] == row
        table[0x4B00 + 2 * i] = (start - 12) & 255
        table[0x4B01 + 2 * i] = start >> 8
    for i, entry in enumerate(table[0x5760 : 0x5760 + 85]):
        if entry & 1:
            assert table[0x5980 + i] == 138
    for depth in range(128):
        rows = [table[0x6A00 + 256 * (h // 2) + 2 * depth + h % 2] for h in range(40)]
        assert rows == sorted(rows, reverse=True)


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Run with link assertions enabled")
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert set(flags) <= set("rdwts")
    data = bytearray(rom)
    code, labels = native()
    if set(flags) & set("rwt"):
        ramps(data)
        flags += "r"
    for f, name, start, end in (
        ("r", "Ramp", 0x4D45, 0x4D6E),
        ("d", "Drop", 0x4054, 0x4076),
        ("d", "Clamp", 0x46BD, 0x46C5),
        ("w", "WetEntry", 0x46AE, 0x46BD),
        ("w", "Wet", 0x4BB0, 0x4C60),
        ("t", "DryEntry", 0x422C, 0x4231),
        ("t", "Dry", 0x4B78, 0x4BB0),
    ):
        hi = labels[name + "End"]
        assert labels[name] == start < hi <= end
        if f in flags:
            data[BASE + start : BASE + hi] = code[start:hi]
    if "s" in flags:
        from doors112 import patch

        return patch(data)
    return checksum(data)


def pace(rom, d=DEADLINE, e=EXTRA, p=POLL, v=VIEW, grid=GRID, lookup=LOOKUP):
    assert 0 < e <= d < 144 and 0 < p < 144 and 0 < v < 144
    data = bytearray(rom)
    assert 0 < grid < 144 and 0 < lookup < 144
    index = 233 * PAGE + 0x41E7
    assert data[0xE9] == build111.GRID and data[index] == build111.LOOKUP
    data[0xE9], data[index] = grid, lookup
    for pc, old, new in (
        (0x7773, build111.DEADLINE, d),
        (0x7781, build111.EXTRA, e),
        (0x7FE7, build111.VIEW, v),
    ):
        addr = 237 * PAGE + pc
        assert data[addr] == old
        data[addr] = new
    assert data[0xF1:0xF8] == bytes.fromhex("f0 44 d6 72 fe 1e dc")
    data[0xF4], data[0xF6] = p, 144 - p
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    flags = dict(ramps="r", drops="d", rises="rwt", combined="rdwt", both=SELECT)
    out = parts(rom, flags[variant])
    return pace(out) if variant == "both" else out


if __name__ == "__main__":
    source = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for variant in VARIANTS:
        image = link(source, variant)
        (OUT / f"{variant}.gbc").write_bytes(image)
        print(variant, sha256(image).hexdigest())
