"""Replace the bank 118 tile writer of the pinned raster build."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from bench95 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum


def assemble(dispatch, lookup):
    src = Path(__file__).with_name("writer95.asm").resolve()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-D",
                f"DISPATCH={int(dispatch)}",
                "-D",
                f"LOOKUP={int(lookup)}",
                "-o",
                "a.o",
                src,
            ],
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], cwd=p, check=True
        )
        symbols = {
            k: int(addr, 16)
            for bank, addr, k in (
                line.replace(":", " ").split()
                for line in (p / "a.sym").read_text().splitlines()
                if line.startswith("01:")
            )
        }
        assert symbols["Writer"] == 0x4000 and symbols["Finish"] == 0x4430
        end = symbols["WriterEnd"]
        assert end <= 0x4600
        return (p / "a.bin").read_bytes(), end, symbols["FastEnd"]


def link(rom, dispatch=True, lookup=True):
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    blob, end, fast = assemble(dispatch, lookup)
    data = bytearray(rom)
    start = 118 * PAGE
    data[start : start + end - 0x4000] = blob[0x4000:end]
    if dispatch:
        # Replace the old Pick helper, already inlined by the direct writer.
        # Leave room for all 36 valid material offsets at $4900..$4923.
        assert 0x4924 < fast <= 0x4A00
        assert rom[start + 0x924 : start + fast - 0x4000] == b"\xff" * (fast - 0x4924)
        assert all(rom[start + 0xB00 + tag] == 0 for tag in (148, 156))
        data[start + 0x800 : start + 0x900] = blob[0x4800:0x4900]
        data[start + 0x924 : start + fast - 0x4000] = blob[0x4924:fast]
    if lookup:
        # Move the phase from bits 0..3 to bits 2..5. The upper two
        # bits of the depth key (the shade) wrap around to bits 0..1.
        def rot(i):
            return ((i << 2) & 255) | (i >> 6)

        assert len({rot(i) for i in range(256)}) == 256
        depth = rom[start + 0xA00 : start + 0xB00]
        assert not any(d & 15 for d in depth) and depth[0] == 0
        data[start + 0xA00 : start + 0xB00] = bytes(map(rot, depth))
        for page in range(start + 0x1400, start + 0x2400, 256):
            for i in range(256):
                data[page + rot(i)] = rom[page + i]
    assert data[start + 0x600 : start + 0x800] == rom[start + 0x600 : start + 0x800]
    assert data[start + 0x900 : start + 0x924] == rom[start + 0x900 : start + 0x924]
    result = checksum(data)
    assert (
        len(result) == len(rom)
        and result[:334] == rom[:334]
        and result[336:start] == rom[336:start]
        and result[start + 0xB00 : start + 0x1400]
        == rom[start + 0xB00 : start + 0x1400]
        and result[start + 0x2400 :] == rom[start + 0x2400 :]
    )
    return result


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    OUT.mkdir(exist_ok=True, parents=True)
    rom = BEFORE.read_bytes()
    for tag in ("dispatch", "lookup", "both"):
        result = link(rom, tag != "lookup", tag != "dispatch")
        (OUT / (tag + ".gbc")).write_bytes(result)
        print(tag, sha256(result).hexdigest())
