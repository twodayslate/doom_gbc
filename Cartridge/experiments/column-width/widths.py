"""Build three stand-alone native trials of angular sampling inside a CGB tile."""

from pathlib import Path
import re
import sys

import numpy as np

import cart
from glide import Glide
from project import OUT
from build import HERE as WORLD
import dictionary as lib

HERE = Path(__file__).parent
BRIDGE = 0x6710
INPUT = Path("plugins/phobos/engine/include/sound_directory.inc")


def projection(n):
    # Represent a full turn as 256 ticks, with five more fractional bits.
    x = (np.arange(n) + 0.5) * 2 / n - 1
    rays = np.rint(np.arctan(x) * 128 / np.pi * 32).astype(int)
    angles = np.arange(256) * np.pi / 128
    dx, dy = np.meshgrid([-11, 0, 11], [-11, 0, 11])
    z = 272 * np.exp(angles * 1j) + dx.reshape(-1, 1) + 1j * dy.reshape(-1, 1)
    phase = np.floor((np.angle(z) * 128 / np.pi + 2) * 32 + 0.5).astype(int) % 8192
    # For every heading and camera phase, verify each cell has at most
    # one transition, including the wrap from bearing 63 to 0.
    bins = (
        (phase[:, (np.arange(256)[:, None] + rays // 32) % 256] + rays % 32) // 128 % 64
    )
    rows = bins.reshape(9, 256, 20, -1)
    assert np.all((np.diff(rows, axis=-1) % 64).sum(axis=-1) <= 1)
    counts = 1 + (np.diff(bins, axis=-1) != 0).sum(axis=-1)
    print(
        n, "distinct bearings (min/mean/max)", counts.min(), counts.mean(), counts.max()
    )
    table = np.stack([128 + phase % 128, phase // 128], axis=1)
    pairs = np.stack([rays // 32, rays % 32], axis=-1)
    return table.astype("u1"), pairs.astype("u1")


def patterns(src):
    # Six equivalent patterns already exist under a different tile number.
    # Replace the aliases without changing a single original pixel.
    tiles, ids, banks = lib.resident()
    art = src["atlas"].reshape(-1, 16)
    bits = np.unpackbits(art.reshape(-1, 8, 2), axis=-1)
    tiles[:18] = bits[:, :, :8] + 2 * bits[:, :, 8:]
    pool = {(int(i), int(b)): im for i, b, im in zip(ids, banks, tiles)}
    # Three bank-1 patterns are also used by Glide but are outside resident().
    # Their classes below are estimated from the in-game flat atlas.
    from scene import raw

    flat = np.unpackbits(
        np.frombuffer(raw[0x3AE928 : 0x3AE928 + 110 * 16], dtype="u1").reshape(
            -1, 8, 2
        ),
        axis=-1,
    )
    for i, t in enumerate(flat[:, :, :8] + 2 * flat[:, :, 8:]):
        pool[i, 8] = t
    nums, attrs = src["nums"], src["attrs"]
    for slot, new, bank, flip in [
        (110, 0, 0, 0),
        (116, 225, 0, 0),
        (119, 192, 0, 0),
        (120, 1, 0, 0),
        (122, 121, 8, 64),
        (127, 118, 8, 0),
    ]:
        old = pool[slot, 8]
        alt = pool[new, bank]
        assert np.array_equal(old, alt[::-1] if flip else alt)
        used = (nums == slot) & ((attrs & 8) != 0)
        nums[used] = new
        attrs[used] = ((attrs[used] & 247) | bank) ^ flip

    # Each cut has a dark-to-light version, mirrored for the reverse.
    cuts = {4: (157, 32), 6: (68, 0)}
    for cut, slot in zip((1, 2, 3, 5, 7), (110, 116, 119, 120, 127), strict=True):
        shape = np.tile(1 + (np.arange(8) >= cut), (8, 1))
        art[slot - 110] = np.frombuffer(lib.encode(shape), "u1")
        cuts[cut] = (slot, 8)
    # Also offer a higher-contrast center split for dark foreground.
    art[12] = np.frombuffer(
        lib.encode(np.tile((np.arange(8) >= 4).astype("u1"), (8, 1))), "u1"
    )
    for i, att in cuts.values():
        if att & 8 == 0:
            t = pool[i, 0]
            if att & 32:
                t = t[:, ::-1]
            assert np.array_equal(
                t, np.tile(1 + (np.arange(8) >= (4 if i == 157 else 6)), (8, 1))
            )
    palids = [0, 1, 2, 3, 5]
    colors = (src["ink"][:, :, None] >> np.array([0, 5, 10])) & 31
    pal = dict(zip(palids, colors))
    rgb = np.array(
        [pal[a & 7][pool[i, a & 8]].mean((0, 1)) for i, a in zip(nums, attrs)]
    )
    # Shared strips get one stable class across all four phases.
    for j in range(128, 252, 4):
        rgb[j : j + 4] = rgb[j : j + 4].mean(0)
    rgb[255] = rgb[0]
    anchors = np.vstack((colors[:, :3].reshape(15, 3), colors[2, 3]))
    classes = np.square(rgb[:, None] - anchors).sum(2).argmin(1).astype("u1")
    keys = [(0, 0)]
    lookup = np.zeros((7, 16, 16), "u1")
    for split in range(1, 8):
        candidates = []
        for reverse in (False, True):
            idx, attr = cuts[8 - split if reverse else split]
            shapes = [(idx, attr, 1, 2)]
            if split == 4:
                shapes.append((122, 8, 0, 1))
            for i, a, lo, hi in shapes:
                for p in palids:
                    left, right = (hi, lo) if reverse else (lo, hi)
                    key = (i, (a ^ (32 if reverse else 0)) | p)
                    if key not in keys:
                        keys.append(key)
                    candidates.append((keys.index(key), pal[p][left], pal[p][right]))
        for lhs, rhs in np.ndindex((16, 16)):
            # Require a material difference and an improvement over keeping
            # the majority tile. No screenshot data is used here.
            cost = min(split, 8 - split) * np.square(anchors[lhs] - anchors[rhs]).sum()
            best = 0
            for k, left, right in candidates:
                loss = (
                    split * np.square(anchors[lhs] - left).sum()
                    + (8 - split) * np.square(anchors[rhs] - right).sum()
                )
                if loss < cost:
                    best = k
                    cost = loss
            lookup[split - 1, lhs, rhs] = best
    ids, at = np.array(keys, "u1").T
    return classes, lookup, ids, at


def compile_src(name, addr, **subs):
    src = (HERE / name).read_text()
    for key, value in subs.items():
        src = src.replace(key, str(value))
    dest = cart.link.work / name
    dest.write_text(src)
    return cart.link.compile_code(dest, addr)


class Width(Glide):
    def __init__(self, n, extra):
        super().__init__(True)
        self.n = n
        self.extra = extra

    def install(self, put, a):
        # Reuse verified *padding* between sound sample data and gain data.
        # Protect sample endpoints with a guard. cart.put also checks every byte.
        spans = re.findall(r"\{(\d+), sfx\d+\+(\d+), (\d+)\}", INPUT.read_text())
        for bank, start in ((484, 0x4A00), (259, 0x5000)):
            end = max(
                0x4000 + int(i) + 16 * int(size)
                for b, i, size in spans
                if int(b) + 256 == bank
            )
            assert end + 128 <= start
        phase, pairs = projection(self.n)
        n = self.n // 20
        code = compile_src("rays.c", 0x5E00, SUB=n, REST=n - 1, STEP=8 // n)
        assert len(code) <= 0x6B00 - 0x5E00
        put(484, 0x4A00, phase.tobytes())
        put(484, 0x5C00, pairs.tobytes())
        put(484, 0x5E00, code)
        put(259, 0x5000, a["book"].tobytes())
        for addr, t in zip((0x5E00, 0x5F00, 0x6600, 0x6700), self.extra):
            put(259, addr, t.tobytes())
        mix = compile_src("compose.c", 0x6800)
        assert len(mix) <= 0x300
        put(259, 0x6800, mix)
        handler = compile_src("dispatch.c", 0xD4C0)
        assert len(handler) <= 64
        size = len(
            compile_src("bridge.c", BRIDGE, BRIDGE_DATA=BRIDGE, SIZE=len(handler))
        )
        copy = compile_src(
            "bridge.c", BRIDGE, BRIDGE_DATA=BRIDGE + size, SIZE=len(handler)
        )
        assert len(copy) == size and BRIDGE + size + len(handler) <= 0x6780
        put(255, BRIDGE, copy + handler)
        return super().install(put, a)

    def assembly(self, name, addr):
        if name == "draw.c":
            src = cart.link.work / name
            src.write_text(
                f"#define DENSE 1\n#define FACETS 1\n#define POST_COLUMNS {BRIDGE}\n"
                + (cart.HERE / name).read_text()
            )
            code = cart.link.compile_code(src, addr)
            assert addr + len(code) <= BRIDGE
            return code
        assert name == "fetch.c"
        source = (WORLD / "fetch.c").read_text()
        marker = "#endif\n    ld a,(#0xd6d4)"
        assert source.count(marker) == 1, "Check the shared record decoder entry"
        dec = source.split(marker)[1]
        assert dec.count("    ei\n") == 1, "Check the shared record decoder exit"
        body = "ld a,(#0xd6d4)" + dec.split("    ei\n")[0] + "    ei"
        code = compile_src(name, 0xD600, RECORD_DECODE=body)
        self.offset = len(code)
        reader = cart.link.compile_code(WORLD / "read.c", 0xD600 + self.offset)
        print("kernel", len(code), len(reader))
        assert len(code) + len(reader) <= 192
        return code + reader


def build(n):
    assert n in (40, 80, 160)
    name = f"Width{n}"
    src = dict(np.load(OUT / "Glide.npz"))
    extra = patterns(src)
    np.savez(
        OUT / (name + ".npz"),
        **src,
        classes=extra[0],
        mix=extra[1],
        mix_ids=extra[2],
        mix_attrs=extra[3],
    )
    cart.build(n, name, Width(n, extra))


if __name__ == "__main__":
    for n in sys.argv[1:] or (40, 80, 160):
        build(int(n))
