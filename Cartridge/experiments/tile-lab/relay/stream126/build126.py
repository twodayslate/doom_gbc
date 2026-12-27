"""Link projection trials on a known v125 cartridge."""

import sys
from hashlib import sha256
from importlib import import_module
from shutil import copyfile

import build125
from compile_relay import checksum

OUT = build125.OUT.parent / "stream126"
TARGET = OUT / "stream126.gbc"
PIN = "10dab42eaf066a2f53b1ad066c5100714c5c54b3e4e9bdc91d65a3b8f79ea44d"
MODULES = ("sky", "kernel", "floor")
TRIALS = (*MODULES, "sky-kernel", "kernel-floor", "sky-floor", TARGET.stem)


def build(name):
    if not __debug__:
        raise RuntimeError("Build with assertions enabled")
    modules = MODULES if name == TARGET.stem else name.split("-")
    assert len(set(modules)) == len(modules) and set(modules) <= set(MODULES)
    data = bytearray(build125.TARGET.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Rebuild project125 before applying the new projector")
    for module in modules:
        import_module(module + "126").apply(data)
    rom = checksum(data)
    assert len(rom) == 8388608
    OUT.mkdir(exist_ok=True, parents=True)
    copyfile(build125.OUT / "maps160.npy", OUT / "maps160.npy")
    (OUT / (name + ".gbc")).write_bytes(rom)
    print(name, len(rom), sha256(rom).hexdigest(), flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:] or TRIALS:
        build(name)
