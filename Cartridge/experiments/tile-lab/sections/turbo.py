"""Optional v90 speed probe. Stage compressed tokens before reading the dictionary."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import strips

BANK = strips.BANK
START = strips.START
SIZE = strips.SIZE
HIT = strips.HIT
CHECKED = strips.CHECKED


def pack(maps, put):
    def framed(blob, **kwargs):
        if kwargs:
            return put(blob, **kwargs)
        length = len(blob) - 1
        assert 16 <= length <= 512 and 0x48 <= blob[0] < 0x68
        # 4 bits dictionary number, 3 bits remainder then block count.
        header = bytes([(blob[0] - 0x48) * 8 + (length & 7), length >> 3])
        return put(header + blob[1:])

    return strips.pack(maps, framed)


def patch(buf):
    strips.patch(buf)
    with TemporaryDirectory() as tmp:
        obj = Path(tmp) / "code.o"
        rom = Path(tmp) / "code.bin"
        subprocess.run(
            ["rgbasm", "-Werror", "-o", obj, Path(__file__).with_suffix(".asm")],
            check=True,
        )
        subprocess.run(["rgblink", "-o", rom, obj], check=True)
        data = rom.read_bytes()
    base = 248 * strips.PAGE
    for start, end in [(0x444D, 0x44EA), (HIT, HIT + 256)]:
        buf[base + start : base + end] = data[start:end]
