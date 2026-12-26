"""Retain hazard coverage in both v90 Shared Tiles rendering paths."""

import ctypes as ct
import struct
from functools import cache
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from capture90 import Mission, ROM, WAD, Wad
from native import hazard_sources, hazard_tiles, read
from studio import geometry, level_chunks, ray_width

OUT = Path("build/shared-v90/sections/liquid")
PAGE = 16384
LUT = 249 * PAGE + 0x3B
# Dark wall or contact shadow, brown walkway, liquid, ripple.
RAMP = ((3, 3, 2), (8, 6, 4), (1, 5, 1), (2, 8, 1))


@cache
def _projection(rom=ROM):
    wad = Wad(WAD)
    world = Mission(rom.read_bytes(), wad, 1)
    sectors, sides, walls, _ = geometry(world, wad)
    sectors = sectors.copy()
    sides = sides.copy()
    sides[:, 2] = [
        lower.startswith(b"NUKE24")
        for _, _, _, lower, _, _ in struct.iter_unpack(
            "<hh8s8s8sH", level_chunks(wad, 1, 1)["SIDEDEFS"]
        )
    ]
    sectors[:, 2] = [
        1 if name.startswith((b"NUK", b"SLIME")) else 2 if name == b"FLOOR5_2" else 0
        for _, _, name, *_ in world.sectors
    ]
    OUT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as temp:
        lib = Path(temp) / "coverage.dylib"
        src = Path(__file__).with_suffix(".cpp")
        subprocess.run(
            ["clang++", "-std=c++17", "-O3", "-fPIC", "-shared", src, "-o", lib],
            check=True,
        )
        draw = ct.CDLL(str(lib.resolve())).coverage
        p, n = ct.c_void_p, ct.c_int
        draw.argtypes = [p, p, p, n, p, p, n, n, p, n]
        draw.restype = None
    return draw, sectors, sides, walls


def coverage(poses, *, width=None, rom=ROM):
    """Subpixel liquid floor, dry surface, lower and upper riser coverage, each in quarters of an LCD pixel."""
    rays = ray_width(width)
    draw, sectors, sides, walls = _projection(rom)
    views, states = zip(*poses)
    cameras = np.array(views, "i4")
    assert (cameras[:, 3] >= 0).all() and (cameras[:, 3] < len(sectors)).all()
    cameras[:, 4] = 41 + 8 * ((cameras[:, 4] + 128) % 256 - 128)
    heights = np.frombuffer(b"".join(states), "i1").reshape(len(views), len(sectors), 2)
    heights = heights.astype("i4") * 8
    tags = np.zeros((len(views), 112, rays or 160, 4), "u1")
    draw(
        sectors.ctypes.data,
        sides.ctypes.data,
        walls.ctypes.data,
        len(walls),
        cameras.ctypes.data,
        heights.ctypes.data,
        len(sectors),
        len(views),
        tags.ctypes.data,
        rays,
    )
    return tags.repeat(160 // rays, axis=2) if 0 < rays < 160 else tags


def _atlas():
    return read("shared_atlas.inc", "shared_atlas")[:3840]


def apply(maps, poses, *, width=None, rom=ROM):
    """Reassign only visible wet cells. Poses contain the raw v90 eye byte."""
    assert maps.shape == (len(poses), 2, 14, 20) and maps.dtype == np.uint8
    out = maps.copy()
    if len(poses):
        tags = coverage(poses, width=width, rom=rom)
        tags = (
            tags.reshape(-1, 14, 8, 20, 8, 4)
            .transpose(0, 1, 3, 2, 4, 5)
            .reshape(-1, 64, 4)
        )
        # Preserve the projected tile pattern and reassign its gray upper
        # bank to the brown ramp only where the exposed riser dominates.
        bank = (tags[:, :, 3].sum(1) >= 64) & (tags.sum((1, 2)) >= 200)
        attr = out[:, 1]
        tint = bank.reshape(-1, 14, 20) & np.isin(attr & 7, [2, 5])
        attr[tint] = (attr[tint] & 248) | 1
        tags[:, :, :2] += tags[:, :, 2:]
        # Ignore tiny slivers. Even a one-pixel horizontal cut occupies
        # eight pixels in the atlas and can exaggerate a nearly hidden pool.
        sel = tags[:, :, 0].sum(1) >= 6 * 4
        wet, dry = (tags[sel, :, i].astype("f") / 4 for i in (0, 1))
        revised = hazard_tiles(_atlas(), wet, dry)
        out.transpose(1, 0, 2, 3)[:, sel.reshape(-1, 14, 20)] = revised
    return out


# The shared renderer uses hardware actors (present_rapid). The software
# path only handles masked walls here, so it never leases palette 6. Append
# a sixth upload exclusively to load_shared_tiles, while the LCD is off.
_UPLOAD = """
SECTION "Shared palette", ROMX[$7fb2], BANK[1]
    ld hl,Colors
    push hl
    ld hl,$0106 ; one palette in slot 6
    push hl
    call $0eac ; set_bkg_palette
    add sp,$3c ; original cleanup + four bytes of arguments
    ret
Colors:
    dw %s
    ASSERT @ == $7fc8
"""


@cache
def _palette():
    OUT.mkdir(exist_ok=True, parents=True)
    colors = ",".join(str(r | g << 5 | b << 10) for r, g, b in RAMP)
    with TemporaryDirectory(dir=OUT) as temp:
        obj, binary = Path(temp) / "ramp.o", Path(temp) / "ramp.bin"
        subprocess.run(
            ["rgbasm", "-Werror", "-o", obj, "-"],
            input=(_UPLOAD % colors).encode(),
            check=True,
        )
        subprocess.run(["rgblink", "-o", binary, obj], check=True)
        return binary.read_bytes()[0x7FB2:0x7FC8]


def patch(buf):
    """Patch a v90 ROM copy before checksumming. Leave both cache pages intact."""
    bank = 254 * PAGE
    end = bank + 0x5FAF
    start = bank + 0x7FB2
    code = _palette()
    assert buf[end - 3 : end + 3] == bytes.fromhex("cd ac 0e e8 38 c9")
    assert buf[start : start + len(code)] == bytes([255]) * len(code)
    buf[end : end + 3] = bytes.fromhex("c3 b2 7f")
    buf[start : start + len(code)] = code
    keys, values = hazard_sources(_atlas())
    lookup = np.frombuffer(buf, "u1", 6144, LUT).reshape(2, -1)
    lookup[:, keys] = values
