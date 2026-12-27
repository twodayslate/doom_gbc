"""Link the portal height loop inside actor_sight in the existing game bank."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from compile_relay import PAGE, checksum

BANK = 238
ENTRY, END = 0x4CEB, 0x4F38
ORIGINAL = "efe1f874b86b135a6da63c06cd1ba4ec71273cb780a5a21405f7450c64b9d757"


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Enable assertions for verification")
    base = (BANK - 1) * PAGE
    assert len(rom) == 512 * PAGE
    assert sha256(rom[base + ENTRY : base + END]).hexdigest() == ORIGINAL
    assert rom[base + END : base + END + 3] == bytes.fromhex("e8 22 c9")
    src = Path(__file__).with_suffix(".asm").resolve()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", src], cwd=p, check=True)
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=p, check=True
        )
        labels = {}
        for line in (p / "a.sym").read_text().splitlines():
            if line.startswith("01:"):
                location, label = line.split()
                labels[label] = int(location[3:], 16)
        end = labels["OpeningEnd"]
        assert labels["Opening"] == ENTRY < end <= END
        code = (p / "a.bin").read_bytes()[ENTRY:end]
    data = bytearray(rom)
    data[base + ENTRY : base + end] = code
    return checksum(data)
