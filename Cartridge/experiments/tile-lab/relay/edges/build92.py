"""Post-link the grid-only edge experiments into the resident surface candidate."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import build91
from compile_relay import PAGE, checksum
import profiles92

BASE = build91.OUT / "both.gbc"
OUT = BASE.parent.parent / "edges"
PIN = "aafe42c25d2d169efe8d0ac902d6313f7b39e6297014ec95f04d5df1092f88d8"


def assemble(risers, contours):
    src = Path(__file__).with_name("edges92.asm").resolve()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-D",
                f"RISERS={int(risers)}",
                "-D",
                f"CONTOURS={int(contours)}",
                "-o",
                "x.o",
                src,
            ],
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "x.sym", "-o", "x.bin", "x.o"], cwd=p, check=True
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(r"\w+:(\w+) (\S+)", (p / "x.sym").read_text())
        }
        return (p / "x.bin").read_bytes(), labels


def link(rom, risers, contours):
    data = bytearray(rom)
    buf, sym = assemble(risers, contours)

    def put(bank, addr, blob, expect=None):
        p = (bank - 1) * PAGE + addr
        end = p + len(blob)
        assert 0x4000 <= addr and end <= (bank + 1) * PAGE
        if expect is None:
            if bank == 115:
                # 85 * 2 map bytes at $547b remain live. The other maps
                # use bank 232, never this clone of the rasterizer.
                assert 0x5525 <= addr <= 0x5F4D - len(blob)
                expect = rom[p:end]
            else:
                expect = bytes([255]) * len(blob)
        assert data[p:end] == expect, (bank, hex(addr), data[p:end][:16])
        data[p:end] = blob

    def section(source, bank, name, last):
        p = (source - 1) * PAGE
        code = buf[p + sym[name] : p + sym[last]]
        expect = None
        if bank == 236:
            expect = rom[235 * PAGE + sym[name] : 235 * PAGE + sym[last]]
        if bank == 234:
            prev = bytes.fromhex(
                "fa ff c2 fe 09 3e 42 c2 00 40 1e f9 21 15 43 c3 a7 3e"
            )
            expect = prev.ljust(len(code), b"\0")
        put(bank, sym[name], code, expect)

    def jump(bank, addr, name, old, call=False):
        put(
            bank,
            addr,
            bytes([0xCD if call else 0xC3]) + sym[name].to_bytes(2, "little"),
            bytes.fromhex(old),
        )

    section(1, 115, "Init", "CasterEnd")
    section(2, 116, "Pack", "PackEnd")
    section(3, 118, "Edge", "EdgeEnd")
    section(4, 234, "Dispatch", "DispatchEnd")
    section(5, 236, "Relief", "ReliefEnd")
    jump(115, 0x4098, "Init", "af e0 a8", True)
    if contours:
        jump(115, 0x421C, "Near", "cd ea 46", True)
        put(115, 0x5A00, profiles92.fractions(rom))
    jump(115, 0x421F, "Rise", "f0 af e0")
    jump(115, 0x4260, "Emit", "cd 15 47", True)
    if risers:
        materials = profiles92.sectors()
        for i in range(3):
            put(115, 0x5700 + 256 * i, materials[i * 256 : i * 256 + 85])
    put(115, 0x5760, profiles92.shores())
    # Map the ordinary pair tables to $54..5b in the new packer bank.
    old = 248 * PAGE
    put(116, 0x4CD8, bytes(v + 16 for v in rom[old + 0x50D8 : old + 0x50FC]))
    put(116, 0x5400, rom[old + 0x4400 : old + 0x4C00])
    deck = rom[117 * PAGE + 0x4B00 : 117 * PAGE + 0x4C00]
    assert deck[148] == deck[156] == 0
    for i, t in enumerate(rom[235 * PAGE + 0x59CB : 235 * PAGE + 0x5CCB]):
        if i % 32 < 20:
            assert deck[t] == 0
    normal = rom[old + 0x4400 : old + 0x4C00]
    put(116, 0x7400, normal.replace(bytes([148]), bytes([156])))
    index, pairs = profiles92.joins(rom, contours)
    put(116, 0x6000, index)
    put(118, 0x4600, pairs)
    jump(118, 0x446A, "Edge", "fe 89 30")
    return checksum(data), len(pairs) // 2


def main():
    if not __debug__:
        raise RuntimeError("Assertions required for checked linking")
    OUT.mkdir(parents=True, exist_ok=True)
    rom = BASE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    for tag in ("risers", "contours", "both"):
        image, n = link(rom, tag != "contours", tag != "risers")
        (OUT / f"{tag}.gbc").write_bytes(image)
        print(tag, len(image), n, "pairs", sha256(image).hexdigest())


if __name__ == "__main__":
    main()
