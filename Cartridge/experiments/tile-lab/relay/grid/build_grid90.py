"""Link a spatial fallback into the 8 MiB single-pass Shared Tiles cartridge."""

from hashlib import sha256
from pathlib import Path
import csv
import re
import subprocess
from tempfile import TemporaryDirectory

from banks90 import PAGE, lock
from compile_relay import checksum
import fans90 as fan
from fans90 import ROOT, SOURCE

PIN = "ac3f190cb54724c188ac759028f57ba6cfa678b0b0a289d73dd427f7d408460d"
TARGET = ROOT / "grid.gbc"


def assembly():
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        asm = Path(__file__).with_name("grid90.asm").resolve()
        subprocess.run(
            ["rgbasm", "-Werror", "-D", "MATERIAL=21627", "-o", "grid.o", asm],
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "grid.sym", "-o", "grid.bin", "grid.o"], cwd=p, check=True
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(r"\w+:(\w+) (\S+)", (p / "grid.sym").read_text())
        }
        return (p / "grid.bin").read_bytes(), labels


def local_writer():
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        asm = Path(__file__).resolve().parents[1] / "single/single.asm"
        subprocess.run(
            ["rgbasm", "-Werror", "-D", "LOCAL_STRIPS=1", "-o", "writer.o", asm],
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "writer.sym", "-o", "writer.bin", "writer.o"],
            cwd=p,
            check=True,
        )
        labels = {
            name: int(pc, 16)
            for pc, name in re.findall(
                r"\w+:(\w+) (\S+)", (p / "writer.sym").read_text()
            )
        }
        return (p / "writer.bin").read_bytes()[2 * PAGE : 3 * PAGE], labels


def install_writer(src, put):
    # No new patterns. The same ID and attribute are stored in adjacent
    # 256-byte pages instead of a padded 32-byte strip.
    from numpy import frombuffer

    code, labels = local_writer()
    for a, b in [("Writer", "WriterEnd"), ("Pick", "PickEnd")]:
        put(118, labels[a], code[labels[a] - PAGE : labels[b] - PAGE])
    data = src[450 * PAGE : 451 * PAGE]
    put(118, 0x4900, bytes(x + 4 for x in data[0x900:0x924]))
    put(118, 0x4A00, data[0xA00:0xB00])
    put(118, 0x4C00, src[249 * PAGE + 0xC00 : 249 * PAGE + 0x1400])
    put(118, 0x5400, data[0x1000:0x2000])
    table = frombuffer(data, "u1", 8192, 8192).reshape(256, 32)
    put(118, 0x6400, table[:, :28].T.tobytes())
    put(236, 0x7409, bytes([118]), "f9")


def save(name, rows):
    with (ROOT / (name + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def build(data=None, radius=fan.RADIUS, local=True):
    if not __debug__:
        raise RuntimeError("Enable assertions when linking")
    src = SOURCE.read_bytes()
    if sha256(src).hexdigest() != PIN:
        import build_single

        assert src == build_single.build()
    rom = bytearray(src)
    lock(rom)

    def put(bank, addr, block, expected=None):
        p = (bank - 1) * PAGE + addr
        assert 0x4000 <= addr and addr + len(block) <= 0x8000
        expected = b"\xff" * len(block) if expected is None else bytes.fromhex(expected)
        assert len(expected) == len(block) and rom[p : p + len(block)] == expected, (
            bank,
            addr,
        )
        rom[p : p + len(block)] = block

    if local:
        install_writer(src, put)
    code, labels = assembly()
    assert labels["GridHit"] == 0x4100
    put(234, 0x4180, bytes.fromhex("1e14210040"), "1ee8219c7e")
    put(232, 0x4117, bytes.fromhex("c3d97f"), "f0c3b7")
    put(232, 0x7FD9, code[PAGE + 0x7FD9 : PAGE + labels["BranchEnd"]])
    put(20, 0x4000, code[PAGE : PAGE + 0x400])
    if data is None:
        data = fan.pack(fan.level(), 3)
    banks, head, stats, directory = data
    for bank, buf in {**banks, **fan.projection()}.items():
        put(bank, PAGE, buf)
    put(20, 0x4800, head)
    put(20, 0x5000, fan.phase(radius))
    shifts = [min(4, max(0, ((x + 128) % 256 - 128 + 4) // 8 + 2)) for x in range(256)]
    put(20, 0x6900, bytes(shifts))
    put(20, 0x6A00, bytes(0x50 + 5 * i for i in shifts))
    angle = [min(63, abs((i + 64) % 128 - 64)) for i in range(256)]
    put(20, 0x6B00, bytes(64 + 4 * (i % 16) for i in angle))
    put(20, 0x6C00, bytes(21 + i // 16 for i in angle))
    put(20, 0x6D00, src[504 * PAGE : 504 * PAGE + 85])
    assert len(rom) == 8 * 1024**2 and rom[256 * PAGE :] == src[256 * PAGE :]
    return checksum(rom), stats


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    rom, stats = build()
    TARGET.write_bytes(rom)
    save("banks", stats)
    print(
        len(stats), sum(v["cameras"] for v in stats), len(rom), sha256(rom).hexdigest()
    )
