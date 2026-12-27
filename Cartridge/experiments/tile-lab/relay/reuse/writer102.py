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
        == "0208adb2dc08c97d43d776835fc2e3b9f8d0f5d9e7ec17cc0c078fddc0b27520"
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
    # The index is seven bits. Bit 7 switches from warm to cool.
    deck = old[0x1300:0x1400] + old[0x1200:0x1300]
    out[off + 0x1200 : off + 0x1400] = deck[1::2] + deck[::2]
    return checksum(out)
