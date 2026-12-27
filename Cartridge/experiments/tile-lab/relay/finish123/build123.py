"""Compile Relay with the v122 primary maps and cartridge tile sheet intact."""

from hashlib import sha256
from shutil import copyfile
from compile_relay import checksum
import build122
import decode123
import fan123
import fast123
import surface123

OUT = build122.OUT.parent / "finish123"
TARGET = OUT / "finish123.gbc"
PIN = "e5894827ac81a14a882b931b29f5a56e5af133d7d54cf931aa82453e52e62fd6"


def build():
    data = bytearray(build122.TARGET.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Rebuild the v122 cartridge before compiling Relay")
    fast123.apply(data)
    decode123.apply(data)
    fan123.apply(data)
    surface123.apply(data)
    rom = checksum(data)
    OUT.mkdir(exist_ok=True, parents=True)
    copyfile(build122.OUT / "maps160.npy", OUT / "maps160.npy")
    TARGET.write_bytes(rom)
    print(TARGET, len(rom), sha256(rom).hexdigest())


if __name__ == "__main__":
    build()
