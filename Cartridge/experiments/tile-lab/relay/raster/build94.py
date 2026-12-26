"""Specialize the first map's 20-ray raster bank, preserving both caches."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from bench94 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum
from measure90 import WAD
from test_episode_consistency import Mission, Wad


def assembly(stream):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = "\n".join(
            Path(__file__).with_name(n + "94.asm").read_text()
            for n in ("stream", "walls")
        )
        subprocess.run(
            ["rgbasm", "-Werror", "-D", f"STREAM={int(stream)}", "-o", "r.o", "-"],
            input=src.encode(),
            cwd=root,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "r.sym", "-o", "r.bin", "r.o"], cwd=root, check=True
        )
        labels = {
            k: int(pc, 16)
            for pc, k in re.findall(r"01:(\w+) (\S+)", (root / "r.sym").read_text())
        }
        return (root / "r.bin").read_bytes(), labels


def link(rom, level, *, stream=True, walls=True):
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    assert len(level.native) == 85
    code, lab = assembly(stream)
    # Keep the CPU-address offsets used by the assembly. Only the
    # upper half of this 32 KiB staging buffer is installed, in bank 115.
    p = 114 * PAGE
    old = rom[p : p + 2 * PAGE]
    bank = bytearray(old)
    touched = []

    def put(a, data, expected=None):
        stop = a + len(data)
        assert 0x4000 <= a < stop <= 0x8000
        assert all(stop <= lo or a >= hi for lo, hi in touched), hex(a)
        if expected:
            assert old[a:stop] == bytes.fromhex(expected), hex(a)
        touched.append((a, stop))
        bank[a:stop] = data

    def section(name):
        a = lab[name]
        put(a, code[a : lab[name + "End"]])

    if stream:
        for name in ("Setup", "Fetch", "Distance", "Metadata", "Closed"):
            section(name)
        put(0x426D, lab["Closed"].to_bytes(2, "little"), "68 44")
        put(
            0x5580, b"".join((0xA700 + 28 * i).to_bytes(2, "little") for i in range(20))
        )
        # Ten pages of 256 perpendicular distances, one per half-screen ray.
        put(0x55C0, bytes(0x5F + min(i, 19 - i) for i in range(20)))
        put(0x55E0, old[0x5F4D:0x5F61])
        put(0x5F00, old[0x5F61:0x6961])
        if not walls:
            put(0x475D, b"\xe0\x55", "4d 5f")
        # Four planes with one pre-scaled material offset per sector.
        for axis in range(2):
            for side in range(2):
                values = bytes(
                    5 * ((old[0x547B + 2 * i + axis] >> (4 * side)) & 7)
                    for i in range(85)
                )
                put(0x7E00 + 256 * axis + 128 * side, values)
        # Keep the door scale lookup intact and align sprite depths.
        put(0x5480, old[0x6961:0x69E1])
        put(0x45EE, b"\x80\x54", "61 69")
        put(0x6900, b"".join((4 * z).to_bytes(2, "little") for z in old[0x5880:0x5900]))
    if walls:
        # A higher ceiling must project to an equal or smaller Y at each
        # distance. Reject incompatible tables before enabling the skip.
        for z in range(128):
            y = [old[0x6A00 + (i // 2) * 256 + 2 * z + (i % 2)] for i in range(40)]
            assert y == sorted(y, reverse=True)
        for name in (
            "Ceiling",
            "NearCeiling",
            "Planes",
            "Paint",
            "Colors",
            "Wall",
            "FillWall",
            "PairFill",
            "Reusable",
        ):
            section(name)
        # The sky bit and the striped ceiling ink are stable across
        # movers. Door height, sector light and phase stay live.
        put(
            0x4900,
            bytes(255 if s[3] & 2 else 192 if s[7] & 16 else 0 for s in level.native),
        )
    out = bytearray(rom)
    out[p + PAGE : p + 2 * PAGE] = bank[PAGE:]
    return checksum(out)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions for linking")
    rom = BEFORE.read_bytes()
    level = Mission(rom, Wad(WAD), 1)
    OUT.mkdir(exist_ok=True, parents=True)
    for tag in ("stream", "walls", "both"):
        result = link(rom, level, stream=tag != "walls", walls=tag != "stream")
        (OUT / (tag + ".gbc")).write_bytes(result)
        print(tag, sha256(result).hexdigest())


if __name__ == "__main__":
    main()
