"""Inline terminal surface projection without changing the shared plane helpers."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from compile_relay import PAGE, checksum

RANGES = (
    (
        "RampBranch",
        0x4828,
        0x482B,
        "4660df391327fc1517d71450b808621c9775caabd8940e1138149d6215c0a57d",
    ),
    (
        "Ramp",
        0x4D45,
        0x4D80,
        "10176b7364d32b4c73c276709efbeb1e5681e821ce7a5dd41151189d657c0c17",
    ),
    (
        "Bands",
        0x5525,
        0x5580,
        "1277e6e380963edb1a411b1284da6a70c6c369a523c9e76bae026410f7a3258b",
    ),
    (
        "Terminal",
        0x43E7,
        0x4405,
        "631fca9c68e420a537e3a167d7a7d9bd13b9f42657b997e41ad2b2f861219b36",
    ),
    (
        "Aperture",
        0x4D9C,
        0x4E00,
        "95c378ddf42b9052cbdd5eb9278c4a3c0671ec89b7cccff19855e7c27f3e9603",
    ),
)


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Enable assertions for verification")
    assert len(rom) == 512 * PAGE
    base = 114 * PAGE
    # Entry instructions inside the existing floor and upper clipping routines.
    assert (
        sha256(rom[base + 0x47E6 : base + 0x48BF]).hexdigest()
        == "19e03cc7b124a002ab9ede0169f5c9f23880b8e68e4eaa0a58949ced249549b1"
    )
    src = Path(__file__).with_suffix(".asm").resolve()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", src], cwd=p, check=True)
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=p, check=True
        )
        labels = {
            k: int(pc, 16)
            for pc, k in re.findall(r"01:(\w+) (\S+)", (p / "a.sym").read_text())
        }
        code = (p / "a.bin").read_bytes()
    data = bytearray(rom)
    for name, start, limit, digest in RANGES:
        assert sha256(rom[base + start : base + limit]).hexdigest() == digest, name
        end = labels[name + "End"]
        assert labels[name] == start < end <= limit
        data[base + start : base + end] = code[start:end]
    return checksum(data)
