"""Add the live strip writer without repacking any cached backgrounds."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import cluster
import encode_cells
import compile_relay as relay
import linker
from precompute import BASE, OUT as WIDE

OUT = WIDE.parent / "single"
PAGE = 16384
SOURCE = WIDE / "dense160.gbc"
EXPECTED = "1eb03cb9fb817cada4977c226ce344c8b098ace298f58fa04e5a5e21a33e04ea"


def assembly():
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        asm = Path(__file__).with_name("single.asm").resolve()
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", asm], cwd=p, check=True)
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=p, check=True
        )
        labels = {
            name: (int(bank, 16), int(pc, 16))
            for bank, pc, name in re.findall(
                r"(\w+):(\w+) (\S+)", (p / "a.sym").read_text()
            )
        }
        return (p / "a.bin").read_bytes(), labels


def canonical(data, base):
    # Check the known wide image. A different GB Studio identifier requires
    # an exact rebuild of the cache against the verified linked input.
    known = base[512:516]
    assert data[512:516] == known
    if sha256(data).hexdigest() == EXPECTED:
        return
    from cartridges import encode
    import numpy as np
    from precompute import load

    folder = WIDE / "full"
    rebuilt, stats = encode(load(folder), np.load(folder / "maps160.npy"))
    if data != rebuilt or stats["entries"] != 1336:
        raise ValueError("Expected the pinned dense160 build")


def build():
    if not __debug__:
        raise RuntimeError("Enable assertions when linking the cartridge")
    base = BASE.read_bytes()
    linker.verify_base(base)
    original = SOURCE.read_bytes()
    canonical(original, base)
    rom = bytearray(original)
    binary, sym = assembly()

    def put(bank, addr, payload, fill=None):
        start = (bank - 1) * PAGE + addr
        assert 0x4000 <= addr < 0x8000 and addr + len(payload) <= 0x8000
        expected = (
            base[start : start + len(payload)]
            if fill is None
            else bytes([fill]) * len(payload)
        )
        assert rom[start : start + len(payload)] == expected, (bank, hex(addr))
        rom[start : start + len(payload)] = payload

    def section(name, bank, fill=None):
        src, pc = sym[name]
        z = sym[name + "End"][1]
        start = (src - 1) * PAGE
        put(bank, pc, binary[start + pc : start + z], fill)

    section("Choose", 236)
    section("Writer", 249)
    section("Encode", 234, 0)
    assert sym["Encode"] == (4, 0x41B5)
    put(234, 0x71F3, bytes.fromhex("cd b5 41"))
    section("Pick", 450, 255)
    layers = relay.generate(base)
    selector, tiles = cluster.fit(layers, base)
    assert len(selector) == 4096 and len(tiles) == 8192
    put(450, 0x4900, bytes(0x50 + 2 * (i // 5) for i in range(36)), 255)
    put(450, 0x4A00, bytes(16 * int(d) for d in relay.DEPTH) * 2, 255)
    put(450, 0x5000, selector, 255)
    put(450, 0x6000, tiles, 255)
    data = bytearray(encode_cells.tables(base))
    assert len(data) == 3584
    data[0xDA0:0xDD8] = layers[0][128:184]
    data[0xDE0:0xDF0] = layers[4][128:144]
    lo = sym["Thunk"][1]
    hi = sym["ThunkEnd"][1]
    assert lo == 0x5100 and hi <= 0x5120
    data[0xD00 : 0xD00 + hi - lo] = binary[PAGE + lo : PAGE + hi]
    put(249, 0x4400, data)
    return relay.checksum(rom)


if __name__ == "__main__":
    data = build()
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "single.gbc").write_bytes(data)
    print("single", len(data), sha256(data).hexdigest())
