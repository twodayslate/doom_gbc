"""Assemble the tile resolver for ROM bank 118."""

from hashlib import sha256
from rgb102 import assemble
from compile_relay import PAGE, checksum


def patch(rom):
    assert __debug__
    off = 118 * PAGE
    old = rom[off : off + PAGE]
    assert (
        sha256(old).hexdigest()
        == "38d1016f676aa7ad37607b14efea41ed9e661626c02426850b55ae56f0780d6e"
    )
    code, labels = assemble(__file__)
    code = code[PAGE:]
    assert (
        labels["Writer"] == 0x4000
        and labels["Finish"] == 0x4430
        and labels["WriterEnd"] <= 0x4600
    )
    assert labels["Remainder"] == 0x4924 and labels["FastEnd"] <= 0x4A00
    out = bytearray(rom)
    for a, b in ((0, 0x600), (0x800, 0x900), (0x924, 0xA00)):
        out[off + a : off + b] = code[a:b]
    return checksum(out)
