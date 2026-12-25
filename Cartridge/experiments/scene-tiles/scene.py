"""Offline scene samples and validation hooks. Run from Cartridge/."""

import hashlib
import json
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from command_history import symbols_for
from test_episode_consistency import Camera, Mission, Wad, encounter

ROOT = Path(__file__).resolve().parents[2]
X = Path(__file__).resolve().parent
D = ROOT / "build/scene-tiles"
D.mkdir(parents=True, exist_ok=True)
BASE = ROOT / "build/doom-fast-v84.gbc"
raw = BASE.read_bytes()
sha = "9ffeaddcd1facaea54bbb9c0dc13a445152e820ccf7878725f98abdb9416d08b"
assert hashlib.sha256(raw).hexdigest() == sha


# The historical experiments always start from the pinned v84 ROM. Its
# spare pattern slots and offset are specific to that build. The current
# cartridge uses these slots for its perspective artwork.
def v84_spare_tiles(image):
    offset = 0x3AEA28
    shapes = image[offset : offset + 112 * 16]
    assert (
        hashlib.sha256(shapes).hexdigest()
        == "be4f1648a2580f320104b2019fa4bfd29fc785cca08b481d35322e7e70a5d374"
    )
    assert not any(shapes[94 * 16 :])
    return offset + 94 * 16


wad = Wad(Path(os.environ.get("WAD", ROOT / "build/optimization-lab/round4/geometry-fixture.wad")))
m = Mission(raw, wad, 1)
sym = symbols_for(BASE)
points = {
    "entry": (1856, 1616),
    "computer": encounter(m)[2:4],
    "pool": (2396, 533),
    "stairs": (1035, 1248),
    "zigzag": (3824, 1278),
    "door": (2260, 496),
    "east": (4032, 1856),
}
points["walk"] = points["entry"]


def hook(gb, name, cb):
    addr = sym[name] if isinstance(name, str) else name
    gb.hook_register(addr >> 16, addr & 65535, lambda _: cb(gb.memory), None)


def meta(r):
    return list(struct.unpack("<HH", bytes(r[0xC182:0xC186]))) + [
        r[0xC1AF],
        r[0xC2D9],
        *r[0xC186:0xC18A],
    ]


def heights(r):
    return bytes(t for i in range(len(m.native)) for t in r[0xC500 + 8 * i : 0xC502 + 8 * i])


def output(r):
    t = bytes(r[0xD000:0xD1C0])
    a = bytes(r[0xD200:0xD3C0])
    z = bytes(r[0xC1B8:0xC208])
    n = bytes(r[7, 0xD3C0:0xD3D4])
    f = bytes(r[7, 0xD540:0xD5E0])
    e = bytes(r[7, 0xD280:0xD3C0])
    assert max(n) <= 8 and bool(max(n)) == bool(r[0xCE04])
    cols = []
    for i, k in enumerate(n):
        depth = int.from_bytes(z[i * 4 : i * 4 + 2], "little")
        assert depth < 1024 and depth % 4 == 0 and z[i * 4 : i * 4 + 2] == z[i * 4 + 2 : i * 4 + 4]
        clips = b"".join(
            bytes([f[i * 8 + j]]) + e[i * 16 + j * 2 : i * 16 + j * 2 + 2] for j in range(k)
        )
        cols.append(t[i::32] + a[i::32] + bytes([depth // 4, k]) + clips)
    return cols


def bands(r):
    p = struct.unpack("<20H", bytes(r[0xD480:0xD4A8]))
    return b"".join(bytes(r[3 if x < 0xB400 else 1, x : x + 28]) for x in p)


def load(name):
    rec = json.loads((D / (name + ".json")).read_text())
    return (
        rec["key"],
        bytes.fromhex(rec["height"]),
        [list(map(bytes.fromhex, t)) for t in rec["cols"]],
        [bytes.fromhex(t) for t in rec["bands"]],
    )


def bake(name):
    x, y = points[name]
    walk = name == "walk"
    size = 240 if walk else 256
    c = Camera(raw, m, 1, sound=True, readiness_refreshes=900)
    gb = c.view(x, y, 192 if walk else 0, 5, hidden=range(m.objects))
    gb.button_press("right")
    gb.tick(12, False)
    record = dict(cols=[], bands=[])
    active = False
    errors = []

    def start(r):
        nonlocal active
        i = len(record["cols"])
        if i >= size:
            return
        r[0xC197] = 192 if walk else i
        if walk:
            r[0xC184:0xC186] = list(struct.pack("<H", 1408 + i))
        active = True

    def end(r):
        nonlocal active
        if not active:
            return
        active = False
        try:
            k = meta(r)
            if walk:
                k[1] = 1408
            assert record.setdefault("key", k) == k, (k, record["key"])
            assert record.setdefault("height", heights(r).hex()) == heights(r).hex()
            assert r[0xC197] == (192 if walk else len(record["cols"]))
            record["bands"].append(bands(r).hex())
            record["cols"].append([t.hex() for t in output(r)])
        except Exception as e:
            errors.append(repr(e))

    hook(gb, "_draw_performance", start)
    hook(gb, "_project_masked_faces", end)
    try:
        for i in range(280):
            gb.tick(10, False)
            assert not errors, errors
            if len(record["cols"]) == size:
                break
        assert len(record["cols"]) == size
        (D / (name + ".json")).write_text(json.dumps(record))
        k, h, cols, b = load(name)
        print(
            name,
            k,
            len(cols),
            len({v[:28] for vs in cols for v in vs}),
            len({v for vs in cols for v in vs}),
            flush=True,
        )
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(bake, sys.argv[1:] or points))
