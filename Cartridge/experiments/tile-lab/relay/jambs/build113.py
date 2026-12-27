"""Link bank 115 terminal surface trials on the v112 cartridge."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import build112
from bench113 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 114 * PAGE
DEADLINE, EXTRA, POLL, VIEW = 102, 76, 114, 104
GRID, LOOKUP = 127, 103
SELECT = "bfsx"


@lru_cache(maxsize=3)
def code(file):
    return assemble(Path(__file__).with_name(file + ".asm"))


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Use link assertions")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    assert set(flags) <= set("cupfrsbgvnlx")
    data = bytearray(rom)
    bank = memoryview(data)[BASE : BASE + 2 * PAGE]
    assert bank[0x4832:0x483F] == bytes.fromhex(
        "f0 a9 83 6f f0 aa ce 00 67 79 c3 b3 47"
    )
    assert set(bank[0x4900:0x4955]) == {0, 192, 255}
    for depth in range(128):
        rows = [bank[0x6A00 + 256 * (h // 2) + 2 * depth + h % 2] for h in range(40)]
        assert rows == sorted(rows, reverse=True)
    if set(flags) & set("ruf"):
        build112.ramps(data)
        old, lab = build112.native()
        bank[0x4D45 : lab["RampEnd"]] = old[0x4D45 : lab["RampEnd"]]
    if "b" in flags:
        private = [
            int.from_bytes(bank[i : i + 2], "little") for i in range(0x5580, 0x55D0, 4)
        ]
        assert private == [0xA700 + 28 * i for i in range(20)]
        for dst in private + [0xB404 + 32 * i for i in range(64)]:
            assert (dst + 12) // 256 == (dst + 27) // 256
        assert bank[0x5525:0x5564] == bytes.fromhex("1a 02 1c 03") * 15 + bytes.fromhex(
            "1a 02 c9"
        )
    for flag, name, start, limit in (
        ("b", "Bands", 0x5525, 0x5564),
        ("c", "Choose", 0x488A, 0x48BF),
        ("p", "Pair", 0x496A, 0x49A0),
        ("u", "Entry", 0x4DA6, 0x4DAA),
        ("u", "Upper", 0x4B78, 0x4BCA),
        ("f", "Lower", 0x4DD1, 0x4DD9),
        ("f", "Deck", 0x4BCA, 0x4C60),
        ("s", "Deck", 0x422C, 0x4250),
        ("s", "Clipped", 0x46CD, 0x46EA),
        ("s", "Paint", 0x5620, 0x5690),
    ):
        if flag not in flags:
            continue
        blob, lab = code("risers113" if flag == "s" else "jambs113")
        end = lab["FaceEnd" if name == "Paint" else name + "End"]
        assert lab[name] == start < end <= limit
        bank[start:end] = blob[start:end]
    if set(flags) & set("gv"):
        binary, lab = code("blank113")
        for name, end, lo, hi in [
            ("Admit", "AdmitEnd", 0x76E1, 0x7701),
            ("Palette", "PaletteEnd", 0x75F4, 0x7614),
            ("Maps", "SameEnd", 0x7719, 0x7769),
        ]:
            if name != "Admit" and "v" not in flags:
                continue
            assert lab[name] == lo < lab[end] <= hi
            i = 243 * PAGE
            data[i + lo : i + lab[end]] = binary[lo : lab[end]]
    assert not ("n" in flags and "l" in flags)
    gate = 243 * PAGE + 0x76F9
    if "n" in flags or "l" in flags:
        assert "g" not in flags
        # Preserve the clock cost and cutoff decisions through line 146.
        assert rom[gate : gate + 8] == bytes.fromhex("78 d6 93 20 03 b1 28 08")
        data[gate - 24 : gate + 8] = rom[gate - 24 : gate + 8]
        if "n" in flags:
            data[gate : gate + 8] = bytes.fromhex("f0 44 d6 93 b1 28 09 00")
        else:
            data[gate + 7] = 0
    if "x" in flags:
        assert not (set(flags) & set("gnl"))
        blob, lab = code("blank113")
        base = 243 * PAGE
        assert rom[gate : gate + 8] == bytes.fromhex("78 d6 93 20 03 b1 28 08")
        data[gate - 24 : gate + 5] = rom[gate - 24 : gate + 5]
        assert set(rom[base + 0x7FD9 : base + 0x8000]) == {255}
        for name in ("Boundary", "Confirm"):
            lo, hi = lab[name], lab[name + "End"]
            data[base + lo : base + hi] = blob[lo:hi]
    return checksum(data)


def pace(rom, d=DEADLINE, e=EXTRA, p=POLL, v=VIEW, grid=GRID, lookup=LOOKUP):
    assert 0 < e <= d < 144 and 0 < p < 144 and 0 < v < 144
    data = bytearray(rom)
    assert 0 < grid < 144 and 0 < lookup < 144
    index = 233 * PAGE + 0x41E7
    assert data[0xE9] == build112.GRID and data[index] == build112.LOOKUP
    data[0xE9], data[index] = grid, lookup
    for pc, old, new in (
        (0x7773, build112.DEADLINE, d),
        (0x7781, build112.EXTRA, e),
        (0x7FE7, build112.VIEW, v),
    ):
        addr = 237 * PAGE + pc
        assert data[addr] == old
        data[addr] = new
    assert data[0xF1:0xF8] == bytes.fromhex("f0 44 d6 72 fe 1e dc")
    data[0xF4], data[0xF6] = p, 144 - p
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    flags = dict(ceilings="c", walls="uf", risers="s", combined="cupfs", both=SELECT)
    img = parts(rom, flags[variant])
    return pace(img) if variant == "both" else img


if __name__ == "__main__":
    source = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for variant in VARIANTS:
        image = link(source, variant)
        (OUT / f"{variant}.gbc").write_bytes(image)
        print(variant, sha256(image).hexdigest())
