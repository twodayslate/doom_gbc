"""Small bank 115 terminal draw variants, all on pinned v109."""

from functools import lru_cache
from compile_relay import PAGE, checksum
from rgb102 import assemble


@lru_cache(maxsize=1)
def code():
    return assemble(__file__)


def patch(rom, flags="dtu"):
    assert set(flags) <= set("dtu")
    out = bytearray(rom)
    binary, lab = code()
    base = 114 * PAGE
    if "d" in flags:
        # Shutter FD, sentinel FE or solid FF. Entry with A=FD needs
        # neither carry nor zero (calls the clipping path immediately).
        assert rom[base + 0x42FC : base + 0x4300] == bytes.fromhex("fe fe 28 26")
    if "t" in flags:
        inks = set(rom[base + 0x5400 : base + 0x5480])
        assert inks == {4, 5, 0x14, 0x15, 0x54, 0x45}, inks
    for key, sym, start, limit, expected in (
        ("d", "Dispatch", 0x426F, 0x4274, "fe fd c2 fc 42"),
        ("t", "Tail", 0x496A, 0x49A0, "e6 0f cb 43 28 05"),
        ("u", "Publish", 0x44BD, 0x44D0, "7b 22 7a 22 7b 22 72"),
    ):
        if key in flags:
            end = lab[sym + "End"]
            assert lab[sym] == start < end <= limit
            src = bytes.fromhex(expected)
            assert rom[base + start : base + start + len(src)] == src
            out[base + start : base + end] = binary[start:end]
    return checksum(out)
