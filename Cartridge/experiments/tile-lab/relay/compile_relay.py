"""Generate an independent live strip renderer from the project's material functions."""

from pathlib import Path
import re
import hashlib
import subprocess
import sys
from tempfile import TemporaryDirectory
import numpy as np

import linker
import expand
from motion import dictionary
from native import pixels
from shared import SLOTS, NATIVE_COLORS
from studio import stock
from precompute import BASE

OUT = BASE.parent.parent / "relay"
PAGE = 16384
# The last bank handles a clipped opening without a terminal surface.
BANKS = [
    333,
    439,
    449,
    450,
    451,
    452,
    453,
    454,
    455,
    456,
    457,
    458,
    461,
    495,
    498,
    499,
    504,
]
MATERIALS = [3, 13, 10, 8, 6, 16, 4, 5]
ZS = np.geomspace(14.0, 710.0, 16)
ZCODES = np.r_[np.arange(64), np.arange(64, 128, 2), np.arange(128, 256, 4)] * 4
DEPTH = np.abs(np.log(np.maximum(1, ZCODES[:, None]) / ZS)).argmin(1)
# Leading/trailing four-line bands in the native ray post.
WALL = [(a << 4) | b for a in (1, 3, 4, 5, 6, 9) for b in (4, 5)]
# Mixed boundaries stay in the live projection. A step texture never
# extends past the actual 4-pixel boundary in the native clip record.
# A full 0x33 riser retains the original sill color. Its terminal
# wall may disappear at an opening even when the riser continues.
EDGES = [[0xB3], [0x3B], [0xB6], [0x6B], [0x4B, 0x5B], [0x04, 0x05], [0x40, 0x50]]


class Fitter:
    def __init__(self, data):
        raw = np.frombuffer(data, "u1", 3840, 498 * PAGE).reshape(240, 16)
        colors = np.frombuffer(data, "<u2", 20, 498 * PAGE + 3840).reshape(5, 4)
        p = (colors[:, :, None] >> [0, 5, 10]) & 31
        rgb, self.op, self.norm = dictionary(pixels(raw).reshape(-1, 64), p)
        self.bank, self.tile = np.array(SLOTS, dtype="u1").T
        self.attr = np.repeat(NATIVE_COLORS, 960)
        self.norm[(self.attr == 3) & (rgb[:, :, 0] >= 112).any(1)] = np.inf
        ink3 = (raw[:, ::2] & raw[:, 1::2]).any(1)
        self.norm[(self.attr == 3) & np.tile(ink3, 20)] = np.inf

    def fit(self, img, allowed):
        src = np.ascontiguousarray(img.reshape(-1, 192), dtype="f")
        opts = np.flatnonzero(np.isin(self.attr, allowed) & np.isfinite(self.norm))
        op = np.ascontiguousarray(self.op[:, opts])
        norm = self.norm[opts]
        ind = []
        for k in range(0, len(src), 1024):
            ind.extend(opts[(src[k : k + 1024] @ op + norm).argmin(1)])
        ind = np.asarray(ind)
        tile = ind % 240
        attrs = self.bank[tile] | ((ind // 240 % 4) * 32).astype("u1") | self.attr[ind]
        return np.stack([self.tile[tile], attrs], -1).reshape(*img.shape[:-3], 2)


def projected(art, material, side, contrast=1.0):
    """Two-by-two subpixel integration at 16 texture phases and 16 log depths."""
    z = ZS[:, None, None, None]
    x = np.arange(16)[None, None, None, :]
    y = np.arange(224)[None, None, :, None]
    u = 2 + 4 * np.arange(16)[None, :, None, None] + ((x + 0.5) / 2 - 4) * z / 80
    v = 87 + ((y + 0.5) / 2 - 56) * z / (160 * 112 / 168)
    tex = art[MATERIALS[material]][
        np.floor(v).astype(int) & 127, np.floor(u).astype(int) & 127
    ].astype("f")
    gain = (0.92 if side else 1.08) * (0.14 + 0.86 / (1 + 0.0038 * z))
    gain = gain * [0.52, 1.0, 0.70, 0.91, 0.63, 1.14, 0.94, 0.68][material]
    # Palette 5 is also modulated by live sector lighting. Reduce the
    # double boost on silver panels. Leave the fixed brass ramp alone.
    if material == 0:
        # Soften the fill under variable sector lighting, keeping the seams.
        tex = tex * 0.82 + 16.0
    if material == 5:
        tex = np.where((tex[..., 0] - tex[..., 2] < 22)[..., None], tex * 0.74, tex)
    if material == 1:
        if side:
            tex *= 0.52
        else:
            gain = np.ones_like(gain)
    if material == 3:
        gain = np.where(tex[:, :, :, :, 2] > 134, 0.21 + gain * 0.64, gain)
    rgb = (tex * gain[..., None]).reshape(16, 16, 14, 8, 2, 8, 2, 3).mean((4, 6))
    if contrast != 1.0:
        mean = rgb.mean((3, 4), keepdims=True)
        rgb = mean + (rgb - mean) * contrast
    return rgb.clip(0, 248)


def edge_profiles():
    # 7 independent edges at 4 distances. Nosing and undersides share
    # neither height nor shading. Profiles are in screen order.
    rows = np.array(
        [
            [16, 16, 16, 16, 32, 24, 16, 16],
            [24, 24, 24, 16, 32, 16, 16, 16],
            [112, 72, 48, 40, 120, 96, 96, 96],
            [96, 96, 96, 88, 120, 64, 40, 40],
            [48, 48, 40, 32, 88, 48, 40, 32],
            [32, 32, 32, 24, 16, 56, 48, 48],
            [48, 48, 48, 32, 16, 24, 32, 32],
        ],
        "f",
    )
    colors = np.array([[1, 1, 1]] * 2 + [[1, 0.70, 0.50]] * 3 + [[1, 1, 1]] * 2)
    return np.broadcast_to(
        rows[:, None, :, None, None]
        * colors[:, None, None, None, :]
        * np.array([1.08, 1.0, 0.89, 0.75])[None, :, None, None, None],
        (7, 4, 8, 8, 3),
    )


def generate(data, contrast=1.0, edges=True):
    art = stock()
    fitter = Fitter(data)
    profiles = edge_profiles()
    caps = b"".join(
        fitter.fit(p, [1] if 2 <= j <= 4 else [5]).tobytes()
        for j, p in enumerate(profiles)
    )
    layers = []
    allowed = [[5, 2], [2, 5], [0], [3, 5], [5], [1, 2, 5], [1], [5]]
    for j, bank in enumerate(BANKS):
        key, side = divmod(j, 2)
        selectors = np.zeros(256, "u1")
        data = b""
        if key < 8:
            rgb = projected(art, key, side, contrast)
            pairs = fitter.fit(rgb, allowed[key])
            padded = np.zeros((256, 32), "u1")
            padded[:, :28] = pairs.reshape(256, 28)
            data = padded.tobytes()
            selectors[WALL] = 1
        actual_caps = caps
        if key == 2:
            # A tall sill carries the terminal surface's olive tint. Keep
            # the cap in shadow, below the ledge and the raised enemies.
            actual_caps = (
                fitter.fit(profiles[:2] * [1.35, 1.60, 0.93], [0]).tobytes() + caps[16:]
            )
        if edges:
            for i, codes in enumerate(EDGES):
                if i < 5 or key < 8:
                    selectors[codes] = 128 + 8 * i
        layers.append(
            bytes(0x60 + DEPTH.astype("u1") * 2)
            + actual_caps.ljust(128, b"\0")
            + selectors.tobytes()
            + data
        )
    return layers


def assembly():
    banks = bytearray(40)
    for j, bank in enumerate(BANKS[:-1]):
        banks[5 * (j // 2) + (j & 1)] = bank - 256
    with TemporaryDirectory() as folder:
        p = Path(folder)
        (p / "banks.bin").write_bytes(banks)
        src = Path(__file__).with_name("projected.asm").resolve()
        subprocess.run(
            ["rgbasm", "-Werror", "-D", f"EMPTY={BANKS[-1] - 256}", "-o", "a.o", src],
            cwd=p,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=p, check=True
        )
        sym = {
            n: (int(b, 16), int(a, 16))
            for b, a, n in re.findall(r"(\w+):(\w+) (\S+)", (p / "a.sym").read_text())
        }
        return (p / "a.bin").read_bytes(), sym


def checksum(buf):
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    return bytes(buf)


def build(contrast=1.0, edges=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for the checked linker")
    buf = bytearray(BASE.read_bytes())
    linker.verify_base(buf)
    patch, sym = assembly()

    def put(bank, addr, old, new):
        off = (bank - 1) * PAGE + addr
        assert len(old) == len(new) and buf[off : off + len(old)] == old, (
            bank,
            hex(addr),
            buf[off : off + len(old)].hex(),
        )
        buf[off : off + len(new)] = new

    def code(label):
        block, pos = sym[label]
        offset = (block - 1) * PAGE
        return patch[offset + pos : offset + sym[label + "End"][1]]

    install = code("Install")
    put(234, 0x41DB, bytes(len(install)), install)
    put(
        234,
        0x7714,
        bytes.fromhex("1ee921186ecda73e"),
        bytes.fromhex("cddb41") + bytes(5),
    )
    put(
        236,
        0x73FC,
        bytes.fromhex("1efd216f7bcda73efaffc2d60920081ef9210040cda73e"),
        code("Choose"),
    )
    put(249, 0x424C, bytes.fromhex("c8feb0"), bytes.fromhex("c3c042"))
    put(249, 0x4280, b"\xff" * 6, bytes.fromhex("fe b0 c2 72 41 c9"))
    finish = code("Finish")
    put(249, 0x42C0, b"\xff" * len(finish), finish)
    n = sym["DispatchEnd"][1] - 0xDF00
    assert 0 < n <= 256
    put(256, 0x7200, b"\xff" * n, patch[4 * PAGE + 0x3200 : 4 * PAGE + 0x3200 + n])
    space = expand.Space(buf)
    block = code("Paint")
    for bank, layer in zip(BANKS, generate(buf, contrast, edges), strict=True):
        assert len(layer) == (0x200 if bank == BANKS[-1] else 0x2200)
        space.reserve(bank, 0x5B80, 0x280 + len(layer))
        put(bank, 0x5B80, b"\xff" * len(block), block)
        put(bank, 0x5E00, b"\xff" * len(layer), layer)
    return checksum(buf)


def write(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    assert len(data) == 512 * PAGE
    (OUT / (name + ".gbc")).write_bytes(data)
    print(name, hashlib.sha256(data).hexdigest(), flush=True)


if __name__ == "__main__":
    rom = build()
    write("r20", rom)
    if "20" not in sys.argv:
        import pair40

        write("r40small", pair40.build(rom))
        write("r40", pair40.build(rom, expanded=True))
