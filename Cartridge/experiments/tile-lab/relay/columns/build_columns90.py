"""Link sub-tile grid projection into the first-mission cartridge."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import math
import re
import subprocess

import build_grid90 as grid
from compile_relay import checksum
import fast20
from shared import SLOTS
import tilemix90

PAGE = 16384
PIN = "59c765b8d4567f6ecc72cabdfa2030986f8fe9bd74f19f8e043a61bd808edb5f"
OUT = grid.ROOT.parent / "columns"
LUT = (21, 22, 23, 24, 111, 112, 113, 114)


def assembly(width):
    assert width in (40, 80, 160)
    src = Path(__file__).with_name("columns90.asm").resolve()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-D",
                f"LOG2_N={int(math.log2(width // 20))}",
                "-o",
                "a.o",
                src,
            ],
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], cwd=p, check=True
        )
        labels = {
            name: (int(b, 16), int(pc, 16))
            for b, pc, name in re.findall(
                r"(\w+):(\w+) (\S+)", (p / "a.sym").read_text()
            )
        }
        return (p / "a.bin").read_bytes(), labels


def projection():
    # Fold each quarter turn twice. At most one of the two plane slopes
    # exceeds one. Store its complementary slope two pages away, so the
    # same four pages also serve the ray reflected across the octant.
    for k, bank in enumerate(LUT):
        data = bytearray()
        for i in range(k * 16, k * 16 + 16):
            for j in (i, 255 - i):
                phi = (j + 0.5) * math.pi / 512
                data += bytes(
                    min(255, max(1, round(t / math.cos(phi)))) for t in range(256)
                )
                data += bytes(round(t * 4 * math.tan(phi)) % 256 for t in range(256))
        assert len(data) == PAGE
        yield bank, PAGE, data
    for s in range(4):
        page, bank = bytearray(), bytearray()
        for yaw in range(256):
            i = (yaw * 4 + (s if s < 2 else s - 4)) % 512
            a = min(i, 511 - i)
            pair = min(a, 255 - a)
            page.append(64 + (pair % 16) * 4 + 2 * (a >= 128))
            bank.append(LUT[pair // 16])
        yield 20, 0x7400 + 512 * s, page + bank


def angles(width):
    phases = width // 20
    offsets = []
    tables = bytearray()
    for i in range(phases):
        ray = [
            math.floor(
                math.atan((x * 8 + (i + 0.5) * 8 / phases - 80) / 80) * 512 / math.pi
            )
            for x in range(20)
        ]
        offsets.extend(ray)
        tables += bytes(((u + 2) // 4) % 256 for u in ray)
        tables += bytes(0x74 + 2 * (u % 4) for u in ray)
    assert len(set(offsets)) == width
    return tables


def compact(rom):
    # Re-index the sparse 64-page dictionary by native atlas slot. A
    # palette and reflection select a page, so all tables fit one bank.
    classes, joined = tilemix90.tables(rom)
    data = bytearray(0x1B00)
    for i, (bank, tile) in enumerate(SLOTS):
        data[0x1900 + 32 * bank + tile] = i
    for i, palette in enumerate(tilemix90.COUNTS):
        for flip in range(4):
            page = 4 * i + flip
            for slot, (bank, tile) in enumerate(SLOTS):
                attr = bank | palette | flip * 32
                data[0x1800 + attr] = 0x40 + page + 16 * bank
                data[page * 256 + slot] = classes[
                    ((flip * 16 + bank + palette) * 256) + tile
                ]
    return data, joined


def widen(rom, width, *, direct=True):
    code, labels = assembly(max(40, width))
    out = bytearray(rom)
    assert len(out) == 512 * PAGE
    assert out[111 * PAGE : 117 * PAGE] == b"\xff" * (6 * PAGE)

    def put(bank, addr, block, old=None):
        assert PAGE <= addr and addr + len(block) <= 2 * PAGE
        start = (bank - 1) * PAGE + addr
        if old is None:
            old = b"\xff" * len(block)
        elif isinstance(old, str):
            old = bytes.fromhex(old)
        assert len(block) == len(old) and out[start : start + len(block)] == old, (
            bank,
            hex(addr),
        )
        out[start : start + len(block)] = block

    # The working copy isolates the vertical fast path from other modes.
    put(115, PAGE, rom[232 * PAGE : 233 * PAGE])
    put(20, 0x43AD, bytes([115]), "e8")
    if direct:
        n, a = labels["Cross"]
        _, b = labels["CrossEnd"]
        block = code[(n - 1) * PAGE + a : (n - 1) * PAGE + b]
        old = rom[231 * PAGE + a : 231 * PAGE + b]
        put(115, a, block, old)
    if width == 20:
        put(20, 0x419C, bytes([115]), "e8")
        return checksum(out)
    for name, bank in (("Batch", 20), ("Last", 118), ("Fold", 116)):
        n, a = labels[name]
        _, b = labels[name + "End"]
        start = (n - 1) * PAGE
        put(bank, a, code[start + a : start + b])
    for bank, pc, block in projection():
        old = rom[bank * PAGE : (bank + 1) * PAGE] if 21 <= bank <= 24 else None
        put(bank, pc, block, old)
    put(20, 0x4600, angles(width))

    def patch(bank, pc, old, new):
        put(bank, pc, bytes.fromhex(new), old)

    patch(20, 0x419B, "1ee821", "c30044")
    put(20, 0x4200, b"\xc3" + labels["SelectFine"][1].to_bytes(2, "little"), "266b46")
    # Complementary Y slope now lives either two pages above or below X.
    patch(20, 0x4385, "c602", "ee02")

    # Keep all non-grid callers of the 232 raster unchanged. The isolated
    # copy skips whole-tick stationary rays and only records one step stack.
    patch(115, 0x40C2, "4d5f", "2bd4")
    patch(115, 0x475D, "4d5f", "2bd4")
    patch(115, 0x40D4, "fa54d5b7283d", "cd00d6c38d41")
    patch(115, 0x467F, "fafec2", "fa3fd4")
    patch(236, 0x740A, "210040", "21c047")
    table, joins = compact(rom)
    put(116, 0x4000, table)
    put(116, 0x6000, joins)
    assert out[25 * PAGE : 111 * PAGE] == rom[25 * PAGE : 111 * PAGE]
    assert out[237 * PAGE :] == rom[237 * PAGE :]
    return checksum(out)


def verify_input(src):
    # GB Studio can change its project identifier between exports. Any
    # alternate input must equal a fresh, verified upstream grid link.
    if sha256(src).hexdigest() != PIN:
        assert src == grid.build()[0], "Rebuild the base grid"


def build():
    if not __debug__:
        raise RuntimeError("Enable assertions when linking")
    src = grid.TARGET.read_bytes()
    verify_input(src)
    OUT.mkdir(exist_ok=True, parents=True)
    fast = fast20.optimize(src)
    for width in (20, 40, 80, 160):
        data = widen(fast, width)
        (OUT / f"w{width}.gbc").write_bytes(data)
        print(width, len(data), sha256(data).hexdigest())


if __name__ == "__main__":
    build()
