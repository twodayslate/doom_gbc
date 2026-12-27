"""Install the row and neighborhood shortcuts into the shared relief pass."""

from hashlib import sha256
from rgb102 import assemble
from compile_relay import PAGE, checksum


def patch(rom):
    assert __debug__
    base = 235 * PAGE
    assert (
        sha256(rom[236 * PAGE : 237 * PAGE]).hexdigest()
        == "08f34940fd32fc7980c240ea1d6862ffeecbaf426aaeeffbbde36fe9dbdaf507"
    )
    lut = rom[base + 0x5CCB : base + 0x5DCB]
    assert all(lut[n << 6] == 144 for n in range(4))
    assert lut[191] == lut[255] == 147
    code, labels = assemble(__file__)
    start, end = labels["Relief"], labels["ReliefEnd"]
    assert start == 0x602F and end <= 0x61FC
    out = bytearray(rom)
    out[base + start : base + end] = code[start:end]
    return checksum(out)
