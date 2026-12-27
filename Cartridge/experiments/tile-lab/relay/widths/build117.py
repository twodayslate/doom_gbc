"""Use v116's native grid renderer for multiple perspective samples per tile."""

import math
import re
import subprocess
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import build116
import build_columns90 as fine
import mix117
import split117
from compile_relay import PAGE, checksum
from fans90 import RADIUS

BEFORE = build116.OUT / "both.gbc"
OUT = BEFORE.parent.parent / "widths"
PIN = "a1348ba3a7d50ab2caf4462dd662a90ab49f0a810104049ac73f858aed3b6c9f"
WIDTHS = (40, 80, 160)
HERE = Path(__file__).resolve().parent


@lru_cache
def assembly(width, split=False, precise=True):
    assert width in WIDTHS
    # Keep all camera-patched WRAM operands at v116 addresses. Fold
    # complementary X/Y scales around the octant, bypass rounded turn tags.
    kernel = (HERE.parent / "slopes/ray110.asm").read_text()
    assert kernel.count("ld d,b\n        inc d\n        inc d") == 1
    kernel = kernel[kernel.index("MACRO SwitchLow") :]
    kernel = (
        kernel.replace(
            "ld d,b\n        inc d\n        inc d",
            "ld a,b\n        xor 2\n        ld d,a",
        )
        .replace("jp $414e", "jp $418d")
        .replace("jp Select", "jp Fine")
    )
    assert not split or width == 40
    source = kernel + (HERE / "wide117.asm").read_text()
    if split:
        source += (HERE / "split117.asm").read_text()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-D",
                f"FINE_PATH={int(precise)}",
                "-D",
                f"SPLIT={int(split)}",
                "-D",
                f"Levels={(width // 20).bit_length() - 1}",
                "-o",
                "a.o",
                "-",
            ],
            input=source.encode(),
            check=True,
            cwd=p,
        )
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], check=True, cwd=p
        )
        labels = {
            name: (int(b, 16), int(pc, 16))
            for b, pc, name in re.findall(
                r"(\w+):(\w+) (\S+)", (p / "a.sym").read_text()
            )
        }
        return (p / "a.bin").read_bytes(), labels


@lru_cache
def shifts():
    def choose(x, y, i):
        theta = (i + 0.5) * math.tau / 1024
        direction = math.atan2(
            y + RADIUS * math.sin(theta), x + RADIUS * math.cos(theta)
        )
        return round(direction * 32 / math.pi) % 64

    stream = bytearray()
    decode = bytes(
        2 * ((i % 64 + (0 < i // 64 <= (s + 2) % 4)) % 64)
        for s in range(4)
        for i in range(256)
    )
    # Encode the first bearing and how many quarter samples use
    # the earlier one. The carry across 63->0 wraps within that slot.
    for y in range(-16, 17, 8):
        for x in range(-16, 17, 8):
            for yaw in range(256):
                expected = [choose(x, y, 4 * yaw + s) for s in (-2, -1, 0, 1)]
                n = expected.count(expected[0]) % 4
                key = expected[0] | (n << 6)
                assert [
                    decode[256 * (s % 4) + key] // 2 for s in (-2, -1, 0, 1)
                ] == expected
                stream.append(key)
    return bytes(stream), decode


def link(rom, width, split=False, threshold=4, precise=True):
    if not __debug__:
        raise RuntimeError("Run without -O")
    assert sha256(rom).hexdigest() == PIN
    buf, labels = assembly(width, split, precise)
    data = bytearray(rom)

    def put(bank, pc, value, old=None):
        assert PAGE <= pc and pc + len(value) <= 2 * PAGE
        if bank == 110:
            assert 0x5500 <= pc < pc + len(value) <= 0x7D00
            assert not any(rom[109 * PAGE + pc : 109 * PAGE + pc + len(value)])
        addr = (bank - 1) * PAGE + pc
        span = slice(addr, addr + len(value))
        assert rom[span] == data[span]
        if old is not None:
            assert data[span] == old, (bank, hex(pc), data[span][:12])
        data[span] = value

    rest = (
        [("Combine", 110), ("PairExit", 116)]
        if split
        else [("Fold", 110), ("Last", 118)]
    )
    for name, bank in [("Batch", 20), ("Fine", 20), ("Direction", 115), *rest]:
        n, pc = labels[name]
        z = labels[name + "End"][1]
        pos = (n - 1) * PAGE
        put(bank, pc, buf[pos + pc : pos + z])
    k = labels["Kernel"][1]
    size = labels["KernelEnd"][1] - k
    assert k == 0xD600 and size == 0xD3 and labels["Prepare"][1] == 0xD61B
    # The inserted page switch moves both clamp branch targets by a byte.
    prefix = bytearray(rom[19 * PAGE + 0x4300 : 19 * PAGE + 0x43A3])
    for jump in (0x8C, 0x91):
        prefix[jump] += 1
    assert buf[0x4300:0x43A3] == prefix
    put(20, 0x4300, buf[0x4300 : 0x4300 + size])
    put(20, 0x405A, bytes([size]), b"\xd2")
    put(20, 0x419B, bytes.fromhex("c30044"), bytes.fromhex("1e7321"))
    if not split:
        put(236, 0x740A, bytes.fromhex("21c047"), bytes.fromhex("210040"))
    for bank, pc, block in fine.projection():
        put(bank, pc, block)
    put(20, 0x4600, fine.angles(width))
    if precise:
        stream, decode = shifts()
        put(20, 0x5000, stream)
        put(20, 0x6E00, decode)
    # Bank 110 contains 41 pointer lists below $5480 and a packed
    # 704-byte suffix above $7d3f. Only use its unoccupied gap.
    assert not any(rom[109 * PAGE + 0x5480 : 109 * PAGE + 0x7D40])
    if split:
        for (bank, pc), block in split117.tables(rom, threshold).items():
            put(bank, pc, block)
    else:
        for pc, block in mix117.tables(rom).items():
            put(110, pc, block)
    assert (
        data[119 * PAGE : 236 * PAGE] == rom[119 * PAGE : 236 * PAGE]
        and data[237 * PAGE :] == rom[237 * PAGE :]
    )
    return checksum(data)


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    for width in WIDTHS:
        r = link(BEFORE.read_bytes(), width)
        assert len(r) == 512 * PAGE
        (OUT / f"w{width}.gbc").write_bytes(r)
        print(width, sha256(r).hexdigest(), flush=True)

    image = link(BEFORE.read_bytes(), 40, True)
    assert len(image) == 512 * PAGE
    (OUT / "split40.gbc").write_bytes(image)
    print("split40", sha256(image).hexdigest())


if __name__ == "__main__":
    build()
