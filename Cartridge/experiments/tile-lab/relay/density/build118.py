"""Build native 128-way cache and material-aware edge variants from split40."""

import math
import re
import struct
import subprocess
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import build117
import edge118
import fans90 as fan
from columns102 import save
from compile_relay import PAGE, checksum

BEFORE = build117.OUT / "split40.gbc"
PIN = "e5fe20ec81bc42a95085c70a1fafdc41c139fcb2a3398e1e4738153cc17d150c"
OUT = build117.OUT.parent / "density"
BANKS = tuple(b for b in fan.CROSSINGS if b < 110)
BASES = (32, 40, 48, 64)
INDEX = 0xC0
N = 128


@lru_cache
def assembly():
    path = Path(__file__).with_name("density118.asm").resolve()
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(["rgbasm", "-Werror", "-o", "a.o", path], cwd=p, check=True)
        subprocess.run(
            ["rgblink", "-n", "a.sym", "-o", "a.bin", "a.o"], cwd=p, check=True
        )
        labels = {
            name: (int(b, 16), int(pc, 16))
            for b, pc, name in re.findall(
                r"(\w+):(\w+) (\S+)", (p / "a.sym").read_text()
            )
        }
        data = (p / "a.bin").read_bytes()

    def unit(name):
        bank, pc = labels[name]
        offset = (bank - 1) * PAGE
        return pc, data[offset + pc : offset + labels[name + "End"][1]]

    return (
        unit("Camera"),
        unit("Subray"),
        unit("Expand"),
        labels["GroupBase"][1] + 1 - PAGE,
    )


def shifts(radius):
    # Encode just the displacement from the whole yaw. Across 25 camera
    # offsets each group of four subrays has one of a few displacement tuples.
    keys = bytearray()
    dictionary = {}
    for y in range(-16, 17, 8):
        for x in range(-16, 17, 8):
            for yaw in range(256):

                def choice(s):
                    a = (4 * yaw + s + 0.5) * math.tau / 1024
                    theta = math.atan2(
                        y + radius * math.sin(a), x + radius * math.cos(a)
                    )
                    return round(theta * N / math.tau + 1e-10) % N

                row = tuple((2 * choice(s) - yaw) % 256 for s in (0, 1, -2, -1))
                keys.append(dictionary.setdefault(row, len(dictionary)))
    table = bytearray(1024)
    for row, k in dictionary.items():
        for i, v in enumerate(row):
            table[256 * i + k] = v
    return keys, table


def trace():
    m = fan.level()
    g = fan.optical(m)
    return [
        (x, y, cells, fan.paths(g, x, y, N))
        for x, y, _, cells in sorted(fan.cameras(m, 3))
    ]


def streams(rows):
    """Place long crossing sequences first. A word pointer addresses up to
    eight banks. A stream can share its tail but can never cross a bank."""
    chunks = {}
    groups = []
    it = iter(BASES)

    def group():
        base = next(it)
        groups.append((base, []))
        chunks[base] = bytearray()
        return base, base, {}

    base, bank, memo = group()
    for x, y, cells, paths in rows:
        while True:
            pos = len(chunks[bank])
            b = bank
            extra = {}
            new = []
            for path in sorted(set(paths) - memo.keys(), key=lambda p: (-len(p), p)):
                if path in extra:
                    continue
                if pos + len(path) > PAGE:
                    b += 1
                    pos = 0
                if b >= base + 8:
                    break
                new.append((b, path))
                addr = ((b - base) * PAGE + pos) // 2
                for j in range(0, len(path), 2):
                    extra.setdefault(path[j:], addr + j // 2)
                pos += len(path)
            else:
                for b, path in new:
                    chunks.setdefault(b, bytearray()).extend(path)
                    bank = b
                memo.update(extra)
                break
            base, bank, memo = group()
        # Sixteen blocks, each containing an MSB-first change mask
        # and one word for each bearing that begins a different path.
        encoded = bytearray()
        last = None
        for i in range(0, N, 8):
            start = len(encoded)
            encoded.append(0)
            for j, r in enumerate(paths[i : i + 8]):
                if r != last:
                    encoded[start] |= 128 >> j
                    encoded.extend(struct.pack("<H", memo[r]))
                    last = r
        assert encoded[0] & 128
        groups[-1][1].append((x, y, cells, encoded))
    return chunks, groups


def layout(rows):
    _, _, (addr, code), operand = assembly()
    assert (
        addr == PAGE
        and len(code) <= INDEX
        and code[operand - 1 : operand + 1] == b"\x3e\x00"
    )
    pages, groups = streams(rows)
    assert pages.keys() <= set(BANKS)
    stats = [
        dict(bank=b, kind="streams", base=b & ~7, used=len(v), cameras=0)
        for b, v in pages.items()
    ]
    pool = iter(b for b in BANKS if b not in pages)
    cells = {}
    for base, indexes in groups:
        bank = None
        slot = limit = 0
        for x, y, coords, record in indexes:
            if (
                bank is None
                or limit - len(record) < INDEX + 2 * (slot + 1)
                or slot >= 256
            ):
                bank = next(pool)
                slot = 0
                limit = PAGE
                buf = pages[bank] = bytearray(PAGE)
                buf[: len(code)] = code
                buf[operand] = base
                stats.append(
                    dict(bank=bank, kind="index", base=base, used=INDEX, cameras=0)
                )
            limit -= len(record)
            struct.pack_into("<H", buf, INDEX + slot * 2, limit + PAGE)
            buf[limit : limit + len(record)] = record
            stats[-1]["cameras"] += 1
            stats[-1]["used"] += 2 + len(record)
            for coord in coords:
                assert coord not in cells
                cells[coord] = bytes((bank, slot, x & 255, y & 255))
            slot += 1
    assert sum(r["cameras"] for r in stats) == len(rows) == 6448
    assert len(cells) == 17395 and all(0 < r["used"] <= PAGE for r in stats)
    return pages, cells, stats


def install(data, rows, radius=fan.RADIUS):
    if not __debug__:
        raise RuntimeError("Enable cartridge integrity checks")
    assert sha256(data).hexdigest() == PIN
    pages, cells, stats = layout(rows)
    for bank in BANKS:
        data[bank * PAGE : (bank + 1) * PAGE] = pages.get(bank, b"").ljust(PAGE, b"\0")
    for (r, c), entry in cells.items():
        h = 20 * PAGE + 0x800 + 2 * (r // 8 * 37 + c // 8)
        bank, page = data[h : h + 2]
        assert 25 <= bank <= 30
        i = bank * PAGE + (page - 64) * 256 + (r % 8) * 32 + (c % 8) * 4
        assert data[i] and data[i + 2 : i + 4] == entry[2:]
        data[i : i + 4] = entry

    def put(pc, buf):
        off = 19 * PAGE + pc
        data[off : off + len(buf)] = buf

    camera, subray, _, _ = assembly()
    assert camera[0] == 0x4100 and subray[0] == 0x421E
    assert data[19 * PAGE + 0x432C : 19 * PAGE + 0x4332] == bytes.fromhex(
        "ea00202a666f"
    )
    put(*camera)
    put(*subray)
    # Jump past the retired pointer fetch. Keep projection and door code intact.
    put(0x432C, bytes.fromhex("ea0fcdea0020"))
    keys, table = shifts(radius)
    put(0x5000, keys)
    put(0x6E00, table)
    return stats


def build():
    OUT.mkdir(exist_ok=True, parents=True)
    src = BEFORE.read_bytes()
    assert sha256(src).hexdigest() == PIN
    rows = trace()
    data = bytearray(src)
    stats = install(data, rows)
    save(OUT / "banks.csv", stats)
    print(
        "banks",
        len(stats),
        sum(r["used"] for r in stats),
        len(BANKS) * PAGE,
        flush=True,
    )
    for name in ("dense", "edges", "both"):
        image = bytearray(src if name == "edges" else data)
        if name != "dense":
            edge118.apply(image)
        result = checksum(image)
        assert len(result) == len(src) == 512 * PAGE
        (OUT / (name + ".gbc")).write_bytes(result)
        print(name, sha256(result).hexdigest(), flush=True)


if __name__ == "__main__":
    build()
