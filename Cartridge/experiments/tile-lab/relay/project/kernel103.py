"""Install the bank 20 ray kernel and update its camera operand addresses."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from compile_relay import PAGE, checksum

PIN = "5da14d62a3ec9cd9ab07503bc3eeb6dc2484c7f066ff2bfc22051afee4b8e675"


def patch(rom, fast_tag=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for bank checks")
    assert sha256(rom[20 * PAGE : 21 * PAGE]).hexdigest() == PIN
    with TemporaryDirectory() as folder:
        src = Path(__file__).with_suffix(".asm").resolve()
        opts = ["-DFAST_TAG=1"] if fast_tag else []
        subprocess.run(
            ["rgbasm", "-Werror", *opts, "-o", "r.o", src], cwd=folder, check=True
        )
        subprocess.run(
            ["rgblink", "-n", "r.sym", "-o", "r.bin", "r.o"], cwd=folder, check=True
        )
        lab = {
            k: int(addr, 16)
            for addr, k in re.findall(
                r"\w+:(\w+) (\S+)", Path(folder, "r.sym").read_text()
            )
        }
        code = Path(folder, "r.bin").read_bytes()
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
    assert rom[offset + 0x4074 : offset + 0x4077] == bytes.fromhex("cd09d6")
    data[offset + 0x4075 : offset + 0x4077] = lab["ReadCell"].to_bytes(2, "little")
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
