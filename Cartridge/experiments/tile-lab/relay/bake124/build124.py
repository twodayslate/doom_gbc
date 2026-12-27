"""Build isolated and combined native precomputation trials."""

import sys
from hashlib import sha256
from importlib import import_module
from shutil import copyfile

import build123
from compile_relay import checksum

OUT = build123.OUT.parent / "bake124"
TARGET = OUT / "bake124.gbc"
PIN = "4e28151f86274161269848c2647d4e7a81f5ac8c14d09e29e6eeb5794d9ce6c5"
MODULES = ("angles", "bands", "compose", "clip", "install")
TRIALS = (
    "angles",
    "bands",
    "compose",
    "angles-bands",
    "angles-compose",
    "bands-compose",
    "angles-bands-compose",
    "angles-bands-compose-clip",
    TARGET.stem,
)


def build(name, modules):
    data = bytearray(build123.TARGET.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Rebuild v123 before applying v124")
    for module in modules:
        import_module(module + "124").apply(data)
    rom = checksum(data)
    OUT.mkdir(exist_ok=True, parents=True)
    copyfile(build123.OUT / "maps160.npy", OUT / "maps160.npy")
    target = OUT / (name + ".gbc")
    target.write_bytes(rom)
    print(name, len(rom), sha256(rom).hexdigest(), flush=True)


if __name__ == "__main__":
    for label in sys.argv[1:] or TRIALS:
        parts = MODULES if label == TARGET.stem else label.split("-")
        assert all(p in MODULES for p in parts)
        build(label, parts)
