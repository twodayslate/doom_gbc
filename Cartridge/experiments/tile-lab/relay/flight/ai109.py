"""Link indexed AI scheduling and three-byte state transfers in bank 247."""

from functools import lru_cache
from hashlib import sha256

from compile_relay import PAGE, checksum
from rgb102 import assemble


@lru_cache(maxsize=1)
def native():
    return assemble(__file__)


def patch(rom, mode="st"):
    if not __debug__:
        raise RuntimeError("Enable assertions for the AI linker")
    assert mode in ("s", "t", "st")
    assert (
        sha256(rom[247 * PAGE : 248 * PAGE]).hexdigest()
        == "b2803ce0c64ad1aacc5978ce5a8179e9d08c4956912972521ac468bebd09273a"
    )
    code, labels = native()
    stride = labels["Strides"]
    assert code[stride : stride + 121] == bytes(
        i if i < 5 else i + i // 3 for i in range(121)
    )
    data = bytearray(rom)
    base = 246 * PAGE
    for key, label, address, limit in (
        ("s", "Schedule", 0x58AA, 0x5A4A),
        ("t", "ReadState", 0x528D, 0x530F),
        ("t", "WriteState", 0x57F0, 0x582A),
    ):
        end = labels[label + "End"]
        assert address == labels[label] < end <= limit
        if key in mode:
            data[base + address : base + end] = code[address:end]
    return checksum(data)
