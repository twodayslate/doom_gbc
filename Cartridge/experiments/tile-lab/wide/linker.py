"""Link projected camera maps and the current native depth and clip vectors.

The engine, palette synchronization and maps in finish.gbc are already
linked. Insert the paired reader into verified padding and free ROM tails.
The two hooks move the original instructions to a guarded fallback.
"""

from functools import lru_cache
from pathlib import Path
import hashlib
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import dense
import depth
import expand
from sections import strips
import window
import zipdepth

BASE = Path("build/shared-v90/finish/finish.gbc")
CANONICAL_SHA = "37e1d80826150a649407115035d705431f59c4fc352b8cdc6bd0b8b93790676f"
ENTRY = (234, 0x4150)
HIT = (234, 0x4170)
MISS = (234, 0x4180)
BSP = (232, 0x7E9C)
PAGE = expand.PAGE


@lru_cache(maxsize=2)
def assemble(compact=False):
    # Reuse the tested lossless readers. These slices contain no stock
    # call addresses other than the dictionary, directory and return banks.
    source = Path(depth.__file__).with_suffix(".asm").read_text()
    zipped = zipdepth.transform(source)
    restore = source.split("DepthHit:\n", 1)[1].split("IF DEF(PAIRED)", 1)[0]
    map_reader = (
        "Reader:\n"
        + Path(strips.__file__)
        .with_suffix(".asm")
        .read_text()
        .split("\nReader:\n", 1)[1]
        .split("    ASSERT @ <=", 1)[0]
    )
    map_reader = map_reader.replace("ld a,249", "ld a,255")
    transfer = "DEF DIFFERENCES EQU 1\nTransfer:\n" + zipped.split("\nTransfer:\n", 1)[
        1
    ].split("\nENDL", 1)[0].replace("ld a,242", f"ld a,{expand.BANK - 256}")
    search = (
        f"DEF DIRECTORY EQU ${expand.DIRECTORY:x}\nDEF FIELDS EQU 6\nSearch:\n"
        + source.split("\nSearch:\n", 1)[1]
        .split("SearchEnd:", 1)[0]
        .replace("            ld a,[$c521]", window._COMPARE)
        + "SearchEnd:\n"
    )
    assert map_reader.count("ld a,255") == 1 and search.count("ld a,[$c188]") == 1
    if compact:
        search = dense.search(search)
    with TemporaryDirectory() as folder:
        d = Path(folder)
        for k, v in [
            ("clip", restore),
            ("reader", map_reader),
            ("transfer", transfer),
            ("search", search),
        ]:
            (d / f"{k}.inc").write_text(v + "\n")
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-o",
                "reader.o",
                Path(__file__).resolve().with_name("reader.asm"),
            ],
            cwd=d,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-o", "reader.bin", "-n", "reader.sym", "reader.o"],
            cwd=d,
            check=True,
        )
        code = (d / "reader.bin").read_bytes()
        labels = {
            line.split()[1]: int(line.split()[0][3:], 16)
            for line in (d / "reader.sym").read_text().splitlines()
            if line and not line.startswith(";")
        }
    assert (labels["Try"], labels["Hit"], labels["Miss"]) == (ENTRY[1], HIT[1], MISS[1])
    assert labels["Search"] == expand.SEARCH
    return code, labels


def install(buf, compact=False):
    code, labels = assemble(compact)
    for bank, segment, addr, size, expected in [
        (234, 1, 0x7714, 8, "1ee921186ecda73e"),
        (234, 1, 0x7B54, 3, "1ee821"),
        (234, 1, ENTRY[1], labels["TryEnd"] - ENTRY[1], "00"),
        (236, 2, labels["Controls"], 5, "ff"),
        (255, 3, labels["Decode"], labels["DecodeEnd"] - labels["Decode"], "ff"),
        (256, 4, 0x7200, labels["TransferEnd"] - 0xDF00, "ff"),
        (expand.BANK, 4, expand.SEARCH, labels["SearchEnd"] - expand.SEARCH, "ff"),
    ]:
        off = (bank - 1) * PAGE + addr
        src = (segment - 1) * PAGE + addr
        signature = bytes.fromhex(expected)
        if len(signature) == 1:
            signature *= size
        assert buf[off : off + size] == signature, (bank, hex(addr))
        assert addr + size <= 0x8000
        buf[off : off + size] = code[src : src + size]


def verify_base(buf):
    if not __debug__:
        raise RuntimeError("Run the ROM linker with Python assertions enabled")
    # GB Studio's project identifier and the resulting global checksum
    # differ between otherwise identical native and browser export paths.
    # Compare every other byte, including all hook sites and free space.
    canonical = bytearray(buf)
    canonical[334:336] = bytes(2)
    canonical[512:516] = bytes(4)
    if hashlib.sha256(canonical).hexdigest() != CANONICAL_SHA:
        raise ValueError("Expected the linked Shared Tiles surface ROM")


def build(rows, maps, grids):
    """Use one grid per eight-byte camera key, one material map per row."""
    assert len(rows) > 0 and rows.keys() == grids.keys()
    assert maps.shape == (len(rows), 2, 14, 20) and maps.dtype == np.uint8
    buf = bytearray(BASE.read_bytes())
    verify_base(buf)
    compact = len(rows) > 815
    install(buf, compact)
    space = dense.Space(buf) if compact else expand.Space(buf)
    # Hold dictionary storage aside until the depth allocator has finished.
    space.reserve(strips.BANK, strips.START, strips.SIZE)
    space.label = "depth"
    dp = zipdepth.pack(rows, space.put)
    space.chunks.append((strips.BANK, strips.START, strips.START + strips.SIZE))
    space.label = "maps"
    mp = strips.pack(dict(zip(rows, maps, strict=True)), space.put)
    index = (dense.directory if compact else directory)(buf, rows, grids, dp, mp)
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    assert len(buf) == 512 * PAGE
    stats = dict(
        space.sizes,
        index=index,
        unused=space.free(),
        entries=len(rows),
        hit=HIT,
        miss=MISS,
    )
    return bytes(buf), stats


def directory(buf, rows, grids, dp, mp):
    states = {}
    buckets = {}
    seen = set()
    for k, (state, _) in rows.items():
        assert len(k) == 8 and len(state) == 170 and k[7] == state[9]
        x, y = struct.unpack_from("<HH", k)
        wire = k[:7] + bytes([window._checked_guard(x, y, tuple(grids[k]))])
        slot = k[0] ^ k[2] ^ k[4] ^ k[7]
        assert (slot, wire) not in seen
        seen.add((slot, wire))
        addr = states.setdefault(state, expand.GUARDS + len(states) * 170)
        buckets.setdefault(slot, []).append(
            wire + dp[k] + mp[k] + struct.pack("<H", addr)
        )
    directory = bytearray(512)
    for slot, entries in buckets.items():
        struct.pack_into("<H", directory, slot * 2, expand.DIRECTORY + len(directory))
        directory.append(len(entries))
        directory.extend(b"".join(entries))
    if (
        expand.DIRECTORY + len(directory) > expand.GUARDS
        or expand.GUARDS + 170 * len(states) > expand.SEARCH
    ):
        raise MemoryError((len(rows), len(states), len(directory)))
    depth.insert(buf, expand.BANK, expand.DIRECTORY, directory)
    for state, addr in states.items():
        depth.insert(buf, expand.BANK, addr, state)
    return len(directory) + 170 * len(states)
