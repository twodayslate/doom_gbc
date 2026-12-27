"""Link v121 on the pinned v120 cartridge with its existing art and geometry."""

from hashlib import sha256
from shutil import copyfile

import axial121
import behind121
import build120
import mask121
import motion121
import project121
import sprite121
import view121
from compile_relay import PAGE, checksum

OUT = build120.OUT.parent / "apertures"
TARGET = OUT / "apertures.gbc"
PIN = "6912b4cf789774be3f794010d579ab007d06ac1930bcc0d008954744fe0b15c1"


def source():
    data = bytearray(build120.TARGET.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Expected the v120 cartridge. Rebuild shutters first.")
    return data


def link(*, single=True):
    data = source()
    mask121.apply(data)
    behind121.apply(data)
    project121.apply(data, clip=True)
    view121.apply(data)
    sprite121.apply(data)
    axial121.apply(data)
    motion121.apply(data, single=single)
    assert len(data) == 512 * PAGE
    return checksum(data)


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    result = link()
    copyfile(build120.OUT / "maps160.npy", OUT / "maps160.npy")
    TARGET.write_bytes(result)
    print(TARGET, sha256(result).hexdigest(), flush=True)


if __name__ == "__main__":
    build()
