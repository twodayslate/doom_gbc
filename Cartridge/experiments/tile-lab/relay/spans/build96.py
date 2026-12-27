"""Install the Hangar surface-span trials in the previous grid raster bank."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from bench96 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum


def assembly():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = Path(__file__).with_name("spans96.asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "s.o", src], cwd=root, check=True)
        subprocess.run(
            ["rgblink", "-n", "s.sym", "-o", "s.bin", "s.o"], cwd=root, check=True
        )
        lab = {
            k: int(pc, 16)
            for pc, k in re.findall(r"01:(\w+) (\S+)", (root / "s.sym").read_text())
        }
        return (root / "s.bin").read_bytes(), lab


def link(rom, *, floor=True, wall=True):
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    code, lab = assembly()
    # Keep CPU addresses in the staging image. Only $4000..$7fff
    # maps into bank 115. Entry points below are called by older code.
    assert lab["NearPlane"] == 0x47E6 and lab["TopClip"] == 0x4876
    assert lab["Pair"] == 0x5690 and lab["FinishWall"] == 0x4D00
    start = 114 * PAGE
    old = rom[start : start + 2 * PAGE]
    bank = bytearray(old)
    patches = []

    def put(a, data, expected=None):
        stop = a + len(data)
        assert 0x4000 <= a < stop <= 0x8000
        assert all(stop <= lo or a >= hi for lo, hi in patches), hex(a)
        if expected is not None:
            assert old[a:stop] == bytes.fromhex(expected), hex(a)
        patches.append((a, stop))
        bank[a:stop] = data

    def section(label):
        a = lab[label]
        put(a, code[a : lab[label + "End"]])

    if floor:
        for label in ("Drop", "Change", "Face", "Rise", "NearPlane", "Deck"):
            section(label)
        # Bias both 22-row ramps by nine bytes to make every row
        # start on a 16-byte boundary.
        put(0x49A0, old[0x49A9:0x4C69])
    if wall:
        for label in (
            "Upper",
            "BothTops",
            "DrawSky",
            "Sky",
            "Phase",
            "Terminal",
            "FinishWall",
            "Pair",
            "TopClip",
        ):
            section(label)
        put(0x473E, lab["Choose"].to_bytes(2, "little"), "87 48")
        # Deduplicate the 28 useful vertical samples in each of 64
        # source columns. Reclaim space for helpers and direct pointers.
        rows = {}
        ptr = []
        for a in range(256):
            base = 0x4C69 + 32 * (a // 4)
            row = old[base : base + 28]
            p = rows.setdefault(row, 0x5000 + 32 * len(rows))
            ptr.append(p)
        assert len(rows) == 25 and max(ptr) + 28 <= 0x5400
        for row, p in rows.items():
            put(p, row)
        put(0x4E00, bytes(p & 255 for p in ptr))
        put(0x4F00, bytes(p >> 8 for p in ptr))
        for a, p in enumerate(ptr):
            base = 0x4C69 + 32 * (a // 4)
            assert bank[p : p + 28] == old[base : base + 28]
        # Joining two sky spans relies on monotonic projection for each
        # possible depth and identical sky material on both sides.
        for z in range(128):
            y = [old[0x6A00 + (i // 2) * 256 + 2 * z + (i % 2)] for i in range(40)]
            assert y == sorted(y, reverse=True)
        # The new table stops at the first byte of the live door scales.
        # Both the canvas and the 32-byte cache slots start on an even
        # address, as required by the INC L in the paired fill.
        assert all(not old[0x5580 + 2 * i] & 1 for i in range(20))
        put(
            0x5400,
            bytes(
                joint if x < 12 else color + 16 if x < 28 else color
                for joint, color in ((0x54, 4), (0x45, 5))
                for x in range(64)
            ),
        )
    assert bank[0x5480:0x5525] == old[0x5480:0x5525]
    assert bank[0x5700:] == old[0x5700:]
    result = bytearray(rom)
    result[start + PAGE : start + 2 * PAGE] = bank[PAGE:]
    return checksum(result)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    OUT.mkdir(exist_ok=True, parents=True)
    base = BEFORE.read_bytes()
    for tag in ("floor", "wall", "both"):
        rom = link(base, floor=tag != "wall", wall=tag != "floor")
        (OUT / (tag + ".gbc")).write_bytes(rom)
        print(tag, sha256(rom).hexdigest())
