"""Link the unit-diagonal player check into the unused tail of the v105 entry."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from compile_relay import PAGE, checksum
from rgb102 import assemble


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_suffix(".asm"))


def patch(rom):
    if not __debug__:
        raise RuntimeError("Enable assertions for native link checks")
    assert len(rom) == 512 * PAGE
    code, labels = native()
    first, end = labels["Diagonal"], labels["DiagonalEnd"]
    assert first == 0x497C < end <= 0x4A07
    buf = bytearray(rom)
    bank = memoryview(buf)[249 * PAGE : 251 * PAGE]
    assert bank[0x4973:first] == bytes.fromhex("22 d1 7b 22 7a 22 79 22 70")
    assert sha256(bank[first:0x4A07]).hexdigest() == (
        "8eb0fd8f220028ec470fd1b4afd83ec24c3dbf9d3b4d549b9a3b55303f395c71"
    )
    assert bank[0x4A07:0x4A10] == bytes.fromhex("f8 09 2a 5f 56 21 04 00 19")
    assert bank[0x4B78:0x4B80] == bytes.fromhex("f8 01 36 01 f8 09 2a 66")
    assert bank[0x4CDF:0x4CE8] == bytes.fromhex("f8 09 2a 66 6f 11 0f 00 19")
    bank[first:end] = code[first:end]
    return checksum(buf)
