"""Link the floor and turn-cache paths into v115's grid projection bank."""

from functools import lru_cache
from hashlib import sha256

from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 114 * PAGE
PIN = "5adcf8d1c26f9211012be1213b5348a6b5b5953520c436500e07feaf08c9461e"
SITES = (
    ("t", "Turn", 0x40D1, 0x410F),
    ("d", "Deck", 0x4BCA, 0x4C60),
    ("d", "Lower", 0x4DD1, 0x4DE0),
)


@lru_cache(maxsize=1)
def native():
    return assemble(__file__)


def patch(rom, flags="dt"):
    if not __debug__:
        raise RuntimeError("Enable link assertions")
    assert len(rom) == 512 * PAGE and set(flags) <= set("dt")
    assert sha256(rom[115 * PAGE : 116 * PAGE]).hexdigest() == PIN
    binary, lab = native()
    data = bytearray(rom)
    for flag, name, lo, hi in SITES:
        end = lab[name + "End"]
        assert lo == lab[name] < end <= hi
        if flag in flags:
            data[BASE + lo : BASE + end] = binary[lo:end]
    return checksum(data)
