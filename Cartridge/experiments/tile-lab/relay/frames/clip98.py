"""Replace only the v97 actor floor clip kernel in the linked image."""

from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from compile_relay import PAGE, checksum

BANK = 241
ENTRY, END = 0x53ED, 0x54B4
ORIGINAL = "54c510893bd2ced22f3300513a2fe85a22e37631f6fd66a5a738fc59ed69d01e"


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Use assertions to verify the actor code before linking")
    base = (BANK - 1) * PAGE
    assert len(rom) == 512 * PAGE
    assert sha256(rom[base + ENTRY : base + END]).hexdigest() == ORIGINAL
    assert rom[base + 0x5BCF : base + 0x5BD2] == bytes.fromhex("cded53")
    src = Path(__file__).with_suffix(".asm").resolve()
    with TemporaryDirectory() as tmp:
        subprocess.run(["rgbasm", "-Werror", "-o", "clip.o", src], cwd=tmp, check=True)
        subprocess.run(
            ["rgblink", "-o", "clip.bin", "-n", "clip.sym", "clip.o"],
            cwd=tmp,
            check=True,
        )
        labels = {}
        for line in Path(tmp, "clip.sym").read_text().splitlines():
            if line.startswith("01:"):
                location, label = line.split()
                labels[label] = int(location[3:], 16)
        end = labels["RapidClipEnd"]
        assert labels["RapidClip"] == ENTRY < end <= END
        code = Path(tmp, "clip.bin").read_bytes()[ENTRY:end]
        assert len(code) == end - ENTRY
    out = bytearray(rom)
    out[base + ENTRY : base + end] = code
    return checksum(out)
