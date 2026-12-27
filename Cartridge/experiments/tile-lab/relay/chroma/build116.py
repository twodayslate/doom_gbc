"""Assemble v116 from the pinned v115 cartridge and resident artwork."""

from hashlib import sha256
from functools import lru_cache
from unittest.mock import patch

import build115
import build114
import pack116
import project116
import finish116
from compile_relay import checksum, PAGE

BEFORE = build115.OUT / "both.gbc"
OUT = build115.OUT.parent / "chroma"
PIN = "01d2bbbf860fd36d76ce4451c36920439a95c1cb7fcb5b9b3c60548b45eb8025"
VARIANTS = ("project", "pack", "speed", "both")
TIMING = ("wrgsc", 112, 96, 110, 108, 105, 120)


def pace(rom, spec):
    with patch.object(build114, "SELECT", build115.TIMING):
        return build115.pace(rom, spec)


@lru_cache(2)
def cpu(rom, variant="speed"):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(rom).hexdigest() == PIN
    assert variant in VARIANTS
    if variant != "project":
        rom = pack116.patch(rom)
    if variant != "pack":
        rom = project116.patch(rom)
    return rom


def link(rom, variant="both"):
    image = cpu(rom, variant)
    if variant in ("speed", "both"):
        image = pace(image, TIMING)
    if variant == "both":
        image = finish116.patch(image)
    assert len(image) == 512 * PAGE and checksum(bytearray(image)) == image
    return image


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    rom = BEFORE.read_bytes()
    for v in VARIANTS:
        image = link(rom, v)
        (OUT / (v + ".gbc")).write_bytes(image)
        print(v, sha256(image).hexdigest())
    parity = OUT / "cpu"
    parity.mkdir(exist_ok=True)
    (parity / "both.gbc").write_bytes(link(rom, "speed"))


if __name__ == "__main__":
    build()
