"""Exact v90 geometry snapshots, including the active stair clip records."""

from pathlib import Path
from functools import lru_cache
import hashlib
import struct
import subprocess

from measure90 import ROM, camera, shots, measure, VIEW_SHARED

OUT = Path("build/shared-v90/four")
PAGE = 16384
BASE = "fab555513a10e7f6246d8a2d1e6c8911947e315f30e4a4989a78186ab78ea3a0"
ENTRY = (234, 0x4150)
HIT = (234, 0x4173)
BSP = (233, 0x7E8A)
# Tail offsets in this v90 build. Each payload must fit wholly in one bank.
GAPS = {
    **{k: 15689 for k in range(257, 274)},
    304: 13149,
    333: 4096,
    334: 8880,
    400: 15689,
    404: 14320,
    438: 10800,
    439: 2240,
    449: 5164,
}


def snapshot(gb, *, wide=False, individual=False):
    """Capture the active columns just before draw_shared_tiles.

    One depth byte encodes two identical 16-bit samples in units of four.
    With individual=True, retain all 40 independent samples for comparisons.
    With wide=True the size tag wraps and the 20 counts are authoritative.
    Keep active step triples only. Unused slots may contain retired data.
    """
    m = gb.memory
    header = bytes(m[0xC182:0xC186]) + bytes(
        m[i] for i in (0xC197, 0xC1AF, 0xC2D9, 0xC521)
    )
    sectors = b"".join(bytes(m[i : i + 2]) for i in range(0xC500, 0xC500 + 8 * 85, 8))
    depth = struct.unpack("<40H", bytes(m[0xC1B8:0xC208]))
    assert not any(z % 4 for z in depth)
    if not individual:
        assert depth[::2] == depth[1::2]
        depth = depth[::2]
    body = bytearray(z // 4 for z in depth)
    for i in (0xD4A8, 0xD4C0, 0xD4E0):
        body.extend(m[i : i + 20])
    clips = bytearray(m[7, 0xD3C0:0xD3D4])
    assert bool(m[0xCE04]) == bool(sum(clips))
    for j, n in enumerate(clips[:20]):
        for q in range(j * 8, j * 8 + n):
            clips.append(m[7, 0xD540 + q])
            clips.extend(m[7, 0xD280 + 2 * q : 0xD282 + 2 * q])
    body.append(len(clips) & 255 if wide else len(clips))
    body.extend(clips)
    for base in (0xD000, 0xD200):
        for i in range(base, base + 448, 32):
            body.extend(m[i : i + 20])
    return header, sectors, m[0xC2FB], bytes(body)


@lru_cache(maxsize=2)
def samples(data):
    c = camera(data)
    results = {}

    def before(_):
        row = snapshot(c.gb)
        results.setdefault(row[0], row)

    try:
        c.gb.hook_register(249, 0x4000, before, None)
        for s in [s for s in shots()[0] if s.background][:14]:
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
        gb = c.view(1856, 1616, 192, VIEW_SHARED)
        measure(gb, ["up"], 300)
        for a in [*range(192, 216), *range(112, 145)]:
            c.view(1856, 1616, a, VIEW_SHARED)
    finally:
        c.gb.stop(save=False)
    return list(results.values())


def insert(buf, bank, addr, payload):
    base = (bank - 1) * PAGE + addr
    p = bytes(buf[base : base + len(payload)])
    assert p == b"\xff" * len(payload) or (
        bank == 234 and addr == 0x4150 and p == bytes(len(p))
    )
    assert addr + len(payload) <= 0x8000
    buf[base : base + len(payload)] = payload


def patch(buf, paired=False, *, source=None, output=OUT, search=(498, 0x7300)):
    """Mutate one v90 ROM copy. The caller recomputes the checksum."""
    stock = ROM.read_bytes()
    assert len(buf) == 512 * PAGE and hashlib.sha256(stock).hexdigest() == BASE
    output.mkdir(exist_ok=True, parents=True)
    prefix = "paired." if paired else "depth."
    flags = ["-DPAIRED=1"] if paired else []
    obj, binary, sym = [output / (prefix + name) for name in ("o", "bin", "sym")]
    subprocess.run(
        [
            "rgbasm",
            "-Werror",
            *flags,
            "-o",
            obj,
            source or Path(__file__).with_suffix(".asm"),
        ],
        check=True,
    )
    subprocess.run(["rgblink", "-o", binary, "-n", sym, obj], check=True)
    labels = {
        line.split()[1]: int(line.split()[0][3:], 16)
        for line in sym.read_text().splitlines()
        if line and not line.startswith(";")
    }
    assert labels["DepthHit"] == HIT[1]
    code = binary.read_bytes()
    for addr, signature in [(0x76C1, "1ee821186ecda73e"), (0x7B01, "1ee921")]:
        base = 233 * PAGE + addr
        check = bytes.fromhex(signature)
        assert buf[base : base + len(check)] == check
        buf[base : base + len(check)] = code[addr : addr + len(check)]
    insert(buf, 234, 0x4150, code[0x4150 : labels["TryEnd"]])
    insert(buf, 234, 0x7FC5, code[0x7FC5 : labels["InstallEnd"]])
    insert(buf, 236, 0x7FEA, code[PAGE + 0x7FEA : PAGE + 0x7FEF])
    if paired:
        insert(
            buf,
            256,
            0x7200,
            code[
                2 * PAGE + 0x7200 : 2 * PAGE + 0x7200 + labels["TransferEnd"] - 0xDF00
            ],
        )
        bank, addr = search
        assert labels["Search"] == addr and labels["TransferEnd"] <= 0xE000
        insert(buf, bank, addr, code[2 * PAGE + addr : 2 * PAGE + labels["SearchEnd"]])
        buf[248 * PAGE + 0x443B : 248 * PAGE + labels["PairedEnd"]] = code[
            3 * PAGE + 0x443B : 3 * PAGE + labels["PairedEnd"]
        ]
    else:
        insert(
            buf, 256, 0x7200, code[2 * PAGE + 0x7200 : 2 * PAGE + labels["SearchEnd"]]
        )


def apply(buf, source=None):
    """Install separate depth and uncompressed map records."""
    patch(buf)
    stock = ROM.read_bytes()
    rows = samples(stock if source is None else bytes(source))
    current = dict(GAPS)
    states = {}
    buckets = {}
    keys = []
    # Best fit leaves useful small tails for simple, flat views.
    for key, state, light, payload in rows:
        gaps = [
            (PAGE - start - len(payload), k)
            for k, start in current.items()
            if start + len(payload) <= PAGE
        ]
        if not gaps:
            continue
        _, bank = min(gaps)
        addr = PAGE + current[bank]
        insert(buf, bank, addr, payload)
        current[bank] += len(payload)
        states.setdefault(state, 0x7FFF - 169 - len(states) * 170)
        slot = key[0] ^ key[2] ^ key[4] ^ key[7]
        buckets.setdefault(slot, []).append(
            key + struct.pack("<BHBH", bank - 256, addr, light, states[state])
        )
        keys.append(key)
    index = bytearray(512)
    for slot, bucket in buckets.items():
        struct.pack_into("<H", index, 2 * slot, 0x7400 + len(index))
        index.append(len(bucket))
        index.extend(b"".join(bucket))
    assert len(index) + 0x7400 <= min(states.values())
    insert(buf, 256, 0x7400, index)
    for state, addr in states.items():
        insert(buf, 256, addr, state)
    entries = sum(current[i] - GAPS[i] for i in current)
    print(
        "depth",
        len(keys),
        "views,",
        entries,
        "payload,",
        len(index),
        "index,",
        len(states) * 170,
        "guard bytes",
    )
    return keys


if __name__ == "__main__":
    data = bytearray(ROM.read_bytes())
    keys = apply(data)
    data[334:336] = bytes(2)
    data[334:336] = (sum(data) & 65535).to_bytes(2, "big")
    (OUT / "depth.gbc").write_bytes(data)
    print([struct.unpack("<HHB", k[:5]) for k in keys])
