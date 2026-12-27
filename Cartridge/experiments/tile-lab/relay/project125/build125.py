"""Link projection trials on a known v124 cartridge."""

import sys
from hashlib import sha256
from importlib import import_module
from shutil import copyfile

import build124
from compile_relay import checksum

OUT = build124.OUT.parent / "project125"
TARGET = OUT / "project125.gbc"
PIN = "bfcc19adfa8a1d646cecbf0bfdde61a201decef606373b7b4ffc9f804b9bd53c"
MODULES = ("ray", "cross", "end", "setup")
TRIALS = (*MODULES, "ray-cross-end", TARGET.stem)


def build(name):
    if not __debug__:
        raise RuntimeError("Build with assertions enabled")
    modules = MODULES if name == TARGET.stem else name.split("-")
    assert len(set(modules)) == len(modules) and set(modules) <= set(MODULES)
    data = bytearray(build124.TARGET.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Rebuild bake124 before applying the new projector")
    for module in modules:
        import_module(module + "125").apply(data)
    rom = checksum(data)
    assert len(rom) == 8388608
    OUT.mkdir(exist_ok=True, parents=True)
    copyfile(build124.OUT / "maps160.npy", OUT / "maps160.npy")
    (OUT / (name + ".gbc")).write_bytes(rom)
    print(name, len(rom), sha256(rom).hexdigest(), flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:] or TRIALS:
        build(name)
