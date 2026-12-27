"""Install the bank 20 ray kernel and update its camera operand addresses."""

from hashlib import sha256
from pathlib import Path
from rgb102 import assemble
from compile_relay import PAGE, checksum

PIN = "a1393f79d709895534aa6d426c5e239816c495642bafa7cb3d218e820f646330"


def patch(rom):
    if not __debug__:
        raise RuntimeError("Enable assertions for bank checks")
    assert sha256(rom[20 * PAGE : 21 * PAGE]).hexdigest() == PIN
    code, lab = assemble(Path(__file__))
    assert (
        lab["Kernel"] == 0xD600 and lab["Select"] == 0x4200 and lab["Image"] == 0x4300
    )
    assert lab["KernelEnd"] <= 0xD6D4
    offset = 19 * PAGE
    data = bytearray(rom)
    size = lab["KernelEnd"] - lab["Kernel"]
    for lo, hi in [(0x4200, 0x4209), (0x4300, 0x4300 + size)]:
        data[offset + lo : offset + hi] = code[lo:hi]
    data[offset + 0x405A] = size
    assert rom[offset + 0x4074 : offset + 0x4077] == bytes.fromhex("cd0cd6")
    assert lab["ReadCell"] == 0xD60C
    # GridHit updates these resident instruction operands once per redraw.
    for ptr, k in [
        (0x4102, "BankNo"),
        (0x410A, "Base"),
        (0x4112, "Page"),
        (0x4125, "Phase"),
        (0x4166, "Frac0"),
        (0x4169, "Neg0"),
        (0x416D, "Origin0"),
        (0x418C, "Frac1"),
        (0x418F, "Neg1"),
        (0x4194, "Origin1"),
    ]:
        assert (
            data[offset + ptr - 1] == 0xEA
            and lab["Kernel"] <= lab[k] < lab["KernelEnd"] - 1
        )
        data[offset + ptr : offset + ptr + 2] = (lab[k] + 1).to_bytes(2, "little")
    return checksum(data)
