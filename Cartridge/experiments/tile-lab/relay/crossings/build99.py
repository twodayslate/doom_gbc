"""Link grid and sight improvements independently against the v98 cartridge."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from bench99 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
import think99


def assemble():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = Path(__file__).with_name("grid99.asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "g.o", source], cwd=tmp, check=True)
        subprocess.run(
            ["rgblink", "-n", "g.sym", "-o", "g.bin", "g.o"], cwd=tmp, check=True
        )
        lab = {}
        for line in (root / "g.sym").read_text().splitlines():
            if line.startswith("01:"):
                addr, label = line.split()
                lab[label] = int(addr[3:], 16)
        return (root / "g.bin").read_bytes(), lab


def grid(rom):
    code, lab = assemble()
    data = bytearray(rom)
    bank = 114 * PAGE
    # Bank 115 still has the original height and sky tables. In v96
    # the two deck ramps ended at $4C60 and the sky was deduplicated.
    # Check every pointer before borrowing two former texture ranges.
    old = rom[bank : bank + 2 * PAGE]
    ranges = {
        "Drop": (0x4000, 0x4098),
        "Branch": (0x421B, 0x421E),
        "Publish": (0x446E, 0x44EE),
        "KnownSky": (0x4665, 0x4687),
        "SkyTest": (0x4C69, 0x4C90),
        "Rise": (0x4C9C, 0x4D00),
        "SkyBounds": (0x4D2A, 0x4D80),
    }
    assert {k[:-3] for k in lab if k.endswith("End")} == set(ranges)
    assert old[0x421B:0x421E] == bytes.fromhex("c3 65 46")
    assert old[0x4687:0x468B] == bytes.fromhex("c1 f0 a1 ba")
    for name, (lo, limit) in ranges.items():
        hi = lab[name + "End"]
        assert lab[name] == lo < hi <= limit
        data[bank + lo : bank + hi] = code[lo:hi]
    assert 0x49A0 + 44 * 16 <= ranges["SkyTest"][0]
    for angle in range(256):
        ptr = old[0x4E00 + angle] + 256 * old[0x4F00 + angle]
        assert 0x4D80 <= ptr and ptr + 28 <= 0x5300
        assert data[bank + ptr : bank + ptr + 28] == old[ptr : ptr + 28]
    return checksum(data)


def link(rom, *, raster=True, think=True):
    if not __debug__:
        raise RuntimeError("Use assertions to verify the cartridge")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    if raster:
        rom = grid(rom)
    if think:
        rom = think99.patch(rom)
    return rom


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    base = BEFORE.read_bytes()
    for tag in VARIANTS:
        rom = link(base, raster=tag != "think", think=tag != "raster")
        (OUT / f"{tag}.gbc").write_bytes(rom)
        print(tag, sha256(rom).hexdigest())
