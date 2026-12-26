"""Compile 40 live bearings and profile paired 4-pixel subcolumns."""

from pathlib import Path
import re
import hashlib
import subprocess
from collections import Counter
import numpy as np
from shared import SLOTS, VIEW_SHARED
from native import pixels
from encode import variants
from measure90 import camera

ROOT = Path(__file__).resolve().parent
OUT = Path("build/shared-v90/wide-live")
BASE = Path("build/shared-v90/finish/finish.gbc")
SLOT = {key: j for j, key in enumerate(SLOTS)}
ATLAS = 498 * 16384
BINS = 255 * 16384 + 0x3D00
HASH = "705f901f7096a98dc27755af20e1d17619adfbc8e90c779a4d038b8777367642"


def link(validate=None):
    OUT.mkdir(parents=True, exist_ok=True)
    buf = bytearray(BASE.read_bytes())
    if validate is not None:
        validate(buf)
    else:
        assert hashlib.sha256(buf).hexdigest() == HASH
    subprocess.run(
        ["rgbasm", "-Werror", "-o", OUT / "pair.o", ROOT / "paired.asm"], check=True
    )
    subprocess.run(
        ["rgblink", "-n", OUT / "pair.sym", "-o", OUT / "pair.bin", OUT / "pair.o"],
        check=True,
    )
    patch = (OUT / "pair.bin").read_bytes()
    sym = {
        n: (int(b, 16), int(v, 16))
        for b, v, n in re.findall(r"(\w+):(\w+) (\S+)", (OUT / "pair.sym").read_text())
    }

    def replace(b, addr, old, new):
        i = (b - 1) * 16384 + addr
        assert len(old) == len(new) and buf[i : i + len(old)] == old, (b, hex(addr))
        buf[i : i + len(old)] = new

    for proc, bank, pad in [("Pair", 234, 0), ("Exit", 249, 255), ("Blend", 255, 255)]:
        b, a = sym[proc]
        offset = (b - 1) * 16384
        end = sym[proc + "End"][1]
        replace(bank, a, bytes([pad]) * (end - a), patch[offset + a : offset + end])
    for b, addr, original in [
        (232, 0x40C2, 0x5F4D),
        (232, 0x475D, 0x5F4D),
        (253, 0x7BC2, 0x7C14),
    ]:
        replace(b, addr, original.to_bytes(2, "little"), bytes.fromhex("2b d4"))
    # Only first-pass step records are suppressed. The support projection
    # itself is still needed for rasterization. The second pass owns clips.
    replace(232, 0x467F, b"\xfa\xfe\xc2", b"\xfa\x3f\xd4")
    replace(234, 0x7B54, bytes.fromhex("1e e8 21"), bytes.fromhex("c3 50 41"))
    replace(249, 0x424C, bytes.fromhex("c8 fe b0"), bytes.fromhex("c3 53 42"))
    assert buf[BINS : BINS + 768] == b"\xff" * 768
    return buf, sym


def write(buf, name):
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    (OUT / name).write_bytes(buf)


def probe(buf, sym):
    c = camera(bytes(buf))
    g = c.gb
    m = g.memory
    frames = []

    def sample(_):
        def plane(b, bank=None):
            v = m[bank, b : b + 448] if bank else m[b : b + 448]
            return np.array(v, "u1").reshape(14, 32)[:, :20]

        frames.append(
            np.stack(
                [plane(0xA300, 3), plane(0xA500, 3), plane(0xD000), plane(0xD200)],
                axis=2,
            )
        )

    g.hook_register(
        249,
        sym["Exit.output"][1],
        lambda _: sample(None) if m[0xD43F] == 0 else None,
        None,
    )
    try:
        for x, y in [
            (1856, 1616),
            (1205, 1232),
            (3824, 1278),
            (2931, 518),
            (2292, 496),
            (1856, 1142),
        ]:
            for angle in range(0, 256, 4):
                c.view(x, y, angle, VIEW_SHARED)
            print("training", x, y, len(frames), flush=True)
    finally:
        c.gb.stop(save=False)
    assert len(frames) == 768
    return np.array(frames)


def merge(buf, cells):
    """Select visible material pairs independent of any screenshot reference."""
    atlas = np.frombuffer(buf, "u1", 3840, ATLAS).reshape(240, 16)
    shapes = variants(pixels(atlas)).reshape(-1, 8, 8)
    existing = np.frombuffer(buf, "u1", 17 * 256, 249 * 16384 + 768).reshape(-1, 2)
    used = {(int(a) & 8, int(t)) for t, a in existing}
    available = iter(sorted(set(SLOTS) - used))
    lib = {shapes[i].tobytes(): s for s, i in SLOT.items() if s in used}

    def shape(t, a):
        return shapes[SLOT[a & 8, t] + ((a & 96) >> 5) * 240]

    pairs = Counter(map(bytes, cells.reshape(-1, 4)))
    slot = {}
    count = 0
    fresh = 0
    for (left_id, la, right_id, ra), freq in pairs.most_common():
        if left_id == right_id or (la & 7) != (ra & 7):
            continue
        idx = (((right_id << 3) | (right_id >> 5)) ^ left_id) & 127
        if idx in slot:
            continue
        left, right = shape(left_id, la), shape(right_id, ra)
        mix = np.column_stack((left[:, :4], right[:, 4:]))
        if np.array_equal(mix, right):
            continue
        k = mix.tobytes()
        if k not in lib:
            entry = next(available, None)
            if entry is None:
                continue
            lib[k] = entry
            fresh += 1
            atlas[SLOT[entry]] = np.packbits(
                np.stack((mix & 1, mix >> 1), axis=1), axis=2
            ).reshape(-1)
        b, t = lib[k]
        value = (t, b | (la & 7))
        slot[idx] = ((left_id, right_id), (la, ra), value)
        count += freq
    for idx, triples in slot.items():
        for j, pair in enumerate(triples):
            a = BINS + 256 * j + 2 * idx
            buf[a : a + 2] = bytes(pair)
    print(
        "patterns",
        fresh,
        "keys",
        len(slot),
        "sample cells",
        count,
        "of",
        cells.size // 4,
    )
    return slot
