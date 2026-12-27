"""Keep exposed terminal floors on the straight path in bank 115."""

from functools import lru_cache
from compile_relay import PAGE, checksum
from rgb102 import assemble


@lru_cache(maxsize=1)
def code():
    return assemble(__file__)


def patch(rom):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    out = bytearray(rom)
    binary, sym = code()
    base = 114 * PAGE
    assert rom[base + 0x4DC5 : base + 0x4DCD] == bytes.fromhex(
        "46 7b b8 38 01 47 f0 a1"
    )
    for first, last, lo, hi in (
        ("TerminalFloor", "TerminalFloorEnd", 0x4DC5, 0x4DE6),
        ("TerminalFloor.clamp", "ClampEnd", 0x4DED, 0x4E00),
    ):
        end = sym[last]
        assert sym[first] == lo < end <= hi
        out[base + lo : base + end] = binary[lo:end]
    for angle in range(256):
        tile = base + rom[base + 0x4E00 + angle] + 256 * rom[base + 0x4F00 + angle]
        assert out[tile : tile + 28] == rom[tile : tile + 28]
    return checksum(out)
