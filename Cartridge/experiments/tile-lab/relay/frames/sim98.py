"""Patch the candidate filter and both projectile consumers without relinking assets."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from compile_relay import PAGE, checksum

PATCHES = (
    (
        "ViewShot",
        1,
        238,
        0x585C,
        0x58AC,
        "c5434902ab08bdb592b02de2f31d7baf93a5df4cbf7bcaa06fa4e182efbcde70",
    ),
    (
        "List",
        2,
        242,
        0x6802,
        0x6859,
        "47d25d8a3bbf97873fb2cef928a6737b7893e22058064965a380309a8b09ae5f",
    ),
    (
        "Live",
        2,
        242,
        0x68FB,
        0x694B,
        "f297bc5d0f5843241560cc0c535beecaec80ac19128cf1c63180d7c4aaee74e4",
    ),
    (
        "Select",
        3,
        247,
        0x5B9C,
        0x5C58,
        "50c10fd93c5a2c9fbf2cdf67cbdb741d1d31ec1dbf84f99ab0982716c62a8a75",
    ),
)


def assembly():
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        source = Path(__file__).with_suffix(".asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", source], cwd=p, check=True)
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=p, check=True
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(r"\w+:(\w+) (\S+)", (p / "a.sym").read_text())
        }
        return (p / "a.bin").read_bytes(), labels


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Enable assertions to verify simulation patches")
    code, lab = assembly()
    data = bytearray(rom)
    assert rom[246 * PAGE + 0x737B : 246 * PAGE + 0x737E] == bytes.fromhex("01875d")
    for label, bank, dest, a, b, digest in PATCHES:
        assert lab[label] == a and lab[label + "End"] <= b
        pos = (dest - 1) * PAGE + a
        assert sha256(rom[pos : pos + b - a]).hexdigest() == digest, label
        image = code[(bank - 1) * PAGE + a : (bank - 1) * PAGE + lab[label + "End"]]
        data[pos : pos + len(image)] = image
    return checksum(data)
