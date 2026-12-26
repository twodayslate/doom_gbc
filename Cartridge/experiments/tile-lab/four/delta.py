"""Pack neighboring camera maps into shared per-bank codebooks for v90 only."""

from collections import Counter
from functools import lru_cache
from pathlib import Path
import hashlib
import struct
import subprocess

import numpy as np

from benchmark_combat import measure
from capture90 import ROM, WAD, VIEW_SHARED, LiveHangar, shots, position
from measure90 import camera

OUT = Path("build/shared-v90/four")
ENTRY = 0x443B
HIT = 0x503B
MISS = 0x44EA
PAGE = 16384
BANKS = [*range(450, 459), 461]
BASE = "fab555513a10e7f6246d8a2d1e6c8911947e315f30e4a4989a78186ab78ea3a0"


def snapshot(gb):
    r = gb.memory
    pose = (*position(gb), r[0xC197], r[0xC1AF], r[0xC2D9])
    state = np.frombuffer(bytes(r[0xC500 : 0xC500 + 680]), "u1")
    return pose, state.reshape(-1, 8)[:, :2].tobytes()


def poses(data):
    c = camera(data)
    try:
        gb = c.view(1856, 1616, 192, VIEW_SHARED)
        _, state = snapshot(gb)
        views = [((1856, 1616, a, 38, 0), state) for a in range(256)]
        # Collect a stock run's walk samples. Do not use the trial's future inputs.
        gb.hook_register(249, 0x4000, lambda _: views.append(snapshot(gb)), None)
        measure(gb, ["up"], 300)
    finally:
        c.gb.stop(save=False)

    c = camera(data)
    try:
        # Fixed controls, with two neighboring headings in each direction.
        # The PC pictures and labels never enter the compressor.
        for s in [s for s in shots()[0] if s.background][:7]:
            x, y, yaw = s.camera[:3]
            gb = c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            (x, y, yaw, zone, eye), state = snapshot(gb)
            for dx in range(-2, 3):
                views.append(((x, y, (yaw + dx) % 256, zone, eye), state))
    finally:
        c.gb.stop(save=False)
    return list(dict.fromkeys(views))


def project(keys):
    p = LiveHangar(ROM, WAD, Path(str(ROM) + ".debug/symbols.noi")).projector
    maps = []
    for (x, y, yaw, zone, eye), state in keys:
        view = (x, y, yaw, zone, 41 + ((eye + 128) % 256 - 128) * 8), state
        p.prepare([view])  # Independent camera, no replay lookahead.
        a = p.maps[view].transpose(1, 2, 0).copy()
        maps.append(a.view("<u2").ravel().tolist())
    return maps


def book(rows):
    return [
        code for code, _ in Counter(i for row in rows for i in row).most_common(255)
    ]


def encode(rows, dictionary):
    rank = {v: i for i, v in enumerate(dictionary)}
    result = []
    for row in rows:
        stream = bytearray()
        for val in row:
            if val in rank:
                stream.append(rank[val])
            else:
                stream.extend(struct.pack("<BH", 255, val))
        result.append(stream)
    return result


def groups(maps, length):
    # The minimum encoded length with a fresh optimal book cannot decrease
    # as rows are added. Fill a bank by finding the last group that fits.
    lo, hi = 0, min(len(maps), length // 280)
    while hi > lo:
        n = (lo + hi + 1) // 2
        size = sum(map(len, encode(maps[:n], book(maps[:n]))))
        if size <= length:
            lo = n
        else:
            hi = n - 1
    return lo


def pack(data, keys, maps):
    assert sum(pose[:2] != (1856, 1616) for pose, _ in keys) < 256
    directory = bytearray(8192)
    states = bytearray()
    offsets = {}
    blocks = []
    sizes = []
    for bank in BANKS:
        if not maps:
            break
        raw = data[bank * PAGE : (bank + 1) * PAGE]
        # Only use the empty part of a verified v90 bank, allowing padding.
        start = (len(raw.rstrip(b"\xff")) + 15) & ~15
        count = groups(maps, PAGE - start - 512)
        if not count:
            continue
        rows, maps = maps[:count], maps[count:]
        group, keys = keys[:count], keys[count:]
        dictionary = book(rows)
        codebook = np.zeros((2, 256), "u1")
        codebook[:, : len(dictionary)] = (
            np.array(dictionary, "<u2").view("u1").reshape(-1, 2).T
        )
        blocks.append(((bank + 1) * PAGE - 512, codebook.tobytes()))
        stream = bytearray()
        for ((x, y, yaw, zone, eye), state), payload in zip(
            group, encode(rows, dictionary), strict=True
        ):
            if state not in offsets:
                offsets[state] = 0x3000 + len(states)
                states.extend(np.frombuffer(state, "u1").reshape(85, 2).T.tobytes())
            entry = struct.pack(
                "<HHBBBBBHH",
                x,
                y,
                yaw,
                zone,
                eye,
                state[9],
                bank - 256,
                PAGE + start + len(stream),
                offsets[state],
            )
            stream.extend(payload)
            if (x, y) == (1856, 1616):
                slot = yaw
            else:
                slot = 256 + (x + y + yaw + state[9]) % 256
                while directory[slot * 16 + 8]:
                    slot = 256 + (slot + 1) % 256
            assert not directory[slot * 16 + 8]
            directory[slot * 16 : slot * 16 + len(entry)] = entry
        blocks.append((bank * PAGE + start, stream))
        sizes.append((bank, count, len(stream) + 512))
    assert not maps, len(maps)
    assert len(offsets) == 2
    assert directory[4096 + 8 :: 16].count(0) > 0
    blocks.append((498 * PAGE + 0x1000, directory + states))
    print("neighboring views", sizes, flush=True)
    print(
        "raw map bytes",
        sum(n * 560 for _, n, _ in sizes),
        "codebooks and tokens",
        sum(n for _, _, n in sizes),
        "index + guards",
        len(directory) + len(states),
        flush=True,
    )
    return blocks


@lru_cache(maxsize=1)
def bake():
    data = ROM.read_bytes()
    assert hashlib.sha256(data).hexdigest() == BASE
    OUT.mkdir(exist_ok=True, parents=True)
    subprocess.run(
        [
            "rgbasm",
            "-Werror",
            "-o",
            OUT / "delta.o",
            Path(__file__).with_suffix(".asm"),
        ],
        check=True,
    )
    subprocess.run(
        ["rgblink", "-o", OUT / "delta.bin", "-n", OUT / "delta.sym", OUT / "delta.o"],
        check=True,
    )
    code = (OUT / "delta.bin").read_bytes()
    keys = poses(data)
    blocks = pack(data, keys, project(keys))
    return blocks, code


def apply(buf):
    blocks, code = bake()
    for i, b in blocks:
        assert set(buf[i : i + len(b)]) == {255}
        buf[i : i + len(b)] = b
    for start in (ENTRY, HIT):
        i = 248 * PAGE + start
        buf[i : i + 256] = code[start : start + 256]


if __name__ == "__main__":
    buf = bytearray(ROM.read_bytes())
    apply(buf)
    buf[249 * PAGE : 249 * PAGE + 3] = struct.pack("<BH", 0xC3, ENTRY)
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    (OUT / "delta-only.gbc").write_bytes(buf)
