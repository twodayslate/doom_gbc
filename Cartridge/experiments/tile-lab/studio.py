"""Generate full-resolution views entirely from the local mesh and new material functions."""

from pathlib import Path
import csv
import ctypes as ct
import struct
from functools import cache
import subprocess
import sys
import numpy as np
from test_walls import level_chunks

HERE = Path(__file__).resolve().parent
D = Path("build/tile-lab")
D.mkdir(exist_ok=True, parents=True)


def stock():
    # All finishes are periodic in world space. No color or art samples from screenshots.
    v, u = np.indices((128, 128))
    x, y = u % 64, v % 64
    rng = np.random.default_rng(8)
    grain = rng.normal(0, 3, u.shape)
    data = []

    def add(color, noise=1):
        data.append(np.clip(color + grain[..., None] * noise, 0, 248).astype("u1"))

    def paint(rgb, light):
        return np.asarray(rgb) * np.asarray(light)[..., None]

    def strip(p, w):
        return 1.0 - 0.45 * (p < 2) + 0.21 * (p == 2) - 0.16 * (p >= w - 2)

    def plate(a, b):
        return strip(u % a, a) * strip(v % b, b)

    def color(p, a, b):
        return np.where(p[..., None], a, b)

    # 0 stone deck, 1 dais, 2 ceiling, 3 grey rail, 4 bronze, 5 green, 6 vertical ribs
    add(
        paint([76, 77, 79], plate(64, 64) * (0.90 + 0.11 * ((x // 16 + y // 16) % 2))),
        1.9,
    )
    add(
        paint([133, 94, 55], plate(64, 32) * (0.94 + 0.1 * ((v // 32 + u // 64) % 2))),
        1.6,
    )
    add(
        paint([91, 93, 93], plate(64, 64) * (0.85 + 0.12 * ((x // 32 + y // 32) % 2))),
        0.9,
    )
    for rgb in ([111, 110, 111], [133, 94, 66], [79, 91, 66]):
        base = plate(64, 32) * (1.0 - 0.09 * ((u // 64 + v // 32) % 2))
        base *= np.where((y >= 26) & (y <= 34), 0.60, 1.0)
        base *= np.where((y == 24) | (y == 35), 1.26, 1.0)
        base *= np.where((abs(x - 32) > 26) & (abs(y % 32 - 16) > 11), 0.73, 1)
        add(paint(rgb, base), 1.7)
    add(
        paint([105, 106, 104], plate(16, 64) * (0.78 + 0.26 * np.cos(x * np.pi / 8))),
        1.0,
    )
    # 7 step nosing, 8 instrument rack, 9 shutter, 10 moss
    add(
        paint(
            [154, 115, 75], np.where(v % 8 == 0, 1.48, np.where(v % 8 > 5, 0.45, 0.87))
        ),
        0.85,
    )
    t = paint([55, 55, 66], plate(32, 32))
    monitor = (x % 32 >= 4) & (x % 32 <= 27) & (y % 32 >= 4) & (y % 32 <= 22)
    t = color(monitor, paint([21, 33, 141], 0.67 + 0.4 * (y % 4 < 2)), t)
    t = color((y % 32 == 26) & (x % 7 < 3), [111, 206, 221], t)
    add(t)
    t = paint([133, 135, 135], strip(x % 32, 32) * strip(y % 16, 16))
    t = color(
        (v % 96 < 9), color(((u + v) // 8) % 2 == 0, [217, 149, 68], [29, 23, 21]), t
    )
    t = color((abs(u - 64) < 4), [30, 30, 29], t)
    t = color((abs(u - 64) > 48), paint([82, 79, 74], strip(u % 8, 8)), t)
    add(t)
    add(
        paint([53, 65, 46], strip((u + (v // 32) * 32) % 64, 64) * strip(v % 32, 32)), 2
    )
    # 11 coolant, 12 basin, 13 caged strip light, 14 ceiling fixture, 15 sky
    wave = (
        1.0
        + 0.13 * np.sin(v * 0.39 + np.sin(u * 0.25) * 1.3)
        + 0.09 * np.cos(u * 0.30 + np.cos(v * 0.31))
    )
    add(paint([33, 85, 23], wave), 2)
    add(paint([16, 20, 127], wave), 1)
    add(paint([228, 228, 221], strip(u % 16, 16) * strip(v % 12, 12)), 0)
    add(
        color(
            (abs(x - 32) < 23) & (abs(y - 32) < 21),
            [187, 198, 187],
            paint([83, 85, 74], plate(64, 64)),
        ),
        0,
    )
    # Ridge silhouettes wrap in azimuth. Industrial daylight with clouds.
    ridge = (
        18
        + 10 * np.sin(u * np.pi / 32.0)
        + 7 * np.cos(u * np.pi / 16.0)
        + 2 * np.cos(u * np.pi / 4.0)
    )
    far = 8 + 7 * np.cos(u * np.pi / 32.0)
    sky = paint(
        [196, 197, 202],
        1.0 - 0.004 * v + 0.039 * np.sin(0.34 * v + 0.6 * np.cos(0.098 * u)),
    )
    sky = color(v > far, paint([113, 115, 121], 1.13 - 0.009 * v), sky)
    sky = color(
        v > ridge,
        paint([38, 42, 46], 0.82 + 0.006 * v + 0.38 * np.cos(0.18 * u + 0.14 * v)),
        sky,
    )
    add(sky, 0.84)
    # 16 ribbed bimetal wall, 17 rough earth, 18 vault, 19 panelled airlock.
    ribs = (u % 64) < 13
    t = color(ribs, [158, 161, 158], [136, 102, 72])
    relief = strip(u % 32, 32) * strip((v + 5) % 32, 32)
    relief *= (
        1.0
        + 0.16 * np.cos(2 * np.pi * u / 32.0)
        - 0.22 * ((v + 5) % 32 < 5)
        + 0.18 * ((v + 5) % 32 == 6)
    )
    t = color((x == 5) & (y % 32 < 20), [212, 206, 192], t)
    add(t * relief[..., None], 1.5)
    add(paint([85, 65, 42], 1.0 + 0.06 * np.sin(0.4 * u + 0.24 * v)), 1.8)
    add(paint([76, 90, 51], plate(32, 32)), 1.1)
    t = paint([145, 146, 146], strip(x, 64) * (0.86 + 0.14 * np.cos(x * 0.098175)))
    t = color(abs(x - 32) > 27, [61, 60, 57], t)
    t = color((v % 72 > 52) & (abs(x - 32) <= 27), [82, 81, 81], t)
    t = color(
        (v % 72 >= 58) & (v % 72 < 66),
        color(((u + v) // 7) % 2 == 0, [207, 137, 50], [24, 26, 26]),
        t,
    )
    t = color((abs(x - 32) < 9) & (v % 72 >= 16) & (v % 72 < 42), [78, 69, 66], t)
    t = color((abs(x - 32) < 5) & (v % 72 >= 20) & (v % 72 < 37), [202, 43, 23], t)
    add(t)
    return np.ascontiguousarray(data, dtype="u1")


def mat(name):
    for prefix, idx in [
        ("FLOOR7_1", 17),
        ("FLOOR7_2", 18),
        ("FLOOR5", 1),
        ("NUKAGE", 11),
        ("FLAT14", 12),
        ("LITE", 13),
        ("TLITE", 14),
        ("F_SKY", 15),
        ("CEIL", 2),
        ("FLOOR7", 2),
        ("FLOOR", 0),
        ("STEP", 7),
        ("SUPPORT", 6),
        ("DOORT", 6),
        ("DOORS", 6),
        ("DOOR", 9),
        ("BIGDOOR", 19),
        ("EXITDOOR", 9),
        ("STARGR", 5),
        ("STARTAN", 16),
        ("BROWNGR", 10),
        ("BROWN", 4),
        ("SLAD", 5),
        ("BRN", 4),
        ("COMP", 8),
        ("TEK", 6),
    ]:
        if name.startswith(prefix.encode()):
            return idx
    return 3


def cameras(group):
    from scene import m, load

    if group == "audit":
        with open("experiments/column-width/scores.csv") as f:
            for r in csv.DictReader(f):
                if (
                    r["grid"] == "pc-4x4"
                    and r["columns"] == "20"
                    and r["group"] in ("rooms", "stairs", "edges", "portals")
                ):
                    yield (
                        r["name"],
                        (
                            int(r["x"]) - m.ox,
                            m.oy - int(r["y"]),
                            int(r["yaw"]),
                            int(r["sector"]),
                            int(r["eye"]),
                        ),
                    )
    else:
        x, y, sec, eye, *_ = load(group)[0]
        eye = ((eye + 128) % 256 - 128) * 8 + 41
        for k in range(240 if group == "walk" else 256):
            yield (
                group,
                (
                    x,
                    y + k if group == "walk" else y,
                    192 if group == "walk" else k,
                    sec,
                    eye,
                ),
            )


@cache
def geometry(m=None, wad=None, *, aligned=False):
    # Historical audits use a pinned ROM. Allow a fresh cartridge build to
    # supply its own E1M1 geometry without loading those local fixtures.
    if m is None:
        from scene import m, wad

    sect = np.array(
        [(a, b, mat(c), mat(d), e) for a, b, c, d, e, *_ in m.sectors], dtype="i4"
    )
    tex = stock()
    if aligned:
        from relay.doors.art119 import panel, reveal, shutter

        tex[9] = panel(narrow=True)[0]
        tex[19] = panel()[0]
        # Separate sliding tracks and offset metal returns from generic ribs.
        tex = np.concatenate((tex, tex[[6]], reveal()[None], tex[[4]], shutter()[None]))

    def side(off, yoff, hi, lo, mid, sec):
        middle = mat(mid)
        if aligned:
            if mid.startswith(b"DOORTRAK"):
                middle = 20
            elif middle == 16 and yoff:
                middle = 21
            elif mid.startswith(b"EXITDOOR") and off >= 64:
                # The outer half of the exit surround is stationary trim.
                middle = 20
            elif middle == 9:
                # Single-sided backing on a sealed opening. Reserve the
                # illuminated pressure panel for an actual moving ceiling.
                middle = 23
            return sec, mat(hi), mat(lo), middle, off, yoff
        return sec, mat(hi), mat(lo), middle, off

    records = struct.iter_unpack("<hh8s8s8sH", level_chunks(wad, 1, 1)["SIDEDEFS"])
    sides = np.array([side(*s) for s in records], dtype="i4")
    if aligned:
        # A concealed door is still a sliding upper wall. Preserve its
        # original bronze finish so the mechanism does not betray the secret.
        for _, _, _, action, _, right, left in m.lines:
            if action == 1 and left != 65535:
                for index in (right, left):
                    if sides[index, 1] == 4:
                        sides[index, 1] = 22
    walls = np.array(
        [
            (*m.edges[:4, i], r, -1 if left == 65535 else left)
            for i, (*_, r, left) in enumerate(m.lines)
        ],
        dtype="i4",
    )
    return sect, sides, walls, tex


def ray_width(width):
    if width is None:
        return 0
    if not isinstance(width, (int, np.integer)) or width not in (20, 40, 80, 160):
        raise ValueError("width must be 20, 40, 80, 160 or None")
    return int(width)


def render(
    group,
    ss,
    lib,
    cylindrical=False,
    *,
    replay=None,
    world=None,
    width=None,
    mask=False,
    sector_light=False,
    unlit=False,
):
    """Use ss × ss desktop sampling, or width center rays with ss vertical samples."""
    rays = ray_width(width)
    if replay is None:
        labels, poses = zip(*cameras(group))
    else:
        poses, heights = replay
        assert not cylindrical and len(poses) == len(heights)
    if cylindrical:
        labels = labels[:4]
        poses = [(*poses[0][:2], a, *poses[0][3:]) for a in (32, 96, 160, 224)]
    sect, sides, walls, tex = geometry() if world is None else world
    sect = sect.copy()
    params = np.array(poses, dtype="i4")
    out = np.empty((len(poses), 112, 160, 3), dtype="u1")
    aligned = sides.shape[1] == 6
    if (sector_light or unlit) and (mask or not aligned or (sector_light and unlit)):
        raise ValueError("Choose one aligned pass for lighting or material tags")
    if mask:
        if not aligned:
            raise ValueError("Coverage requires aligned door geometry")
        from relay.doors.art119 import panel

        tex = np.zeros_like(tex)
        tex[9] = panel(narrow=True)[1]
        tex[19] = panel()[1]
        tex[20:24, :, :, 0] = 255
    if (
        sides.shape[1] not in (5, 6)
        or sides.dtype != np.int32
        or not sides.flags.c_contiguous
    ):
        raise ValueError("Unexpected projector sidedef layout")
    draw = (
        lib.render_aligned if aligned else (lib.render_columns if rays else lib.render)
    )
    draw.argtypes = [ct.c_void_p] * 3 + [
        ct.c_int,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_int,
        ct.c_int,
        ct.c_void_p,
        ct.c_double,
        ct.c_int,
    ]
    render_pass = 3 if unlit else (2 if sector_light else int(mask))
    extra = (rays, render_pass) if aligned else ((rays,) if rays else ())
    draw.argtypes = [*draw.argtypes, *([ct.c_int] * len(extra))]
    draw.restype = None

    def batch(i, j):
        draw(
            sect.ctypes.data,
            sides.ctypes.data,
            walls.ctypes.data,
            len(walls),
            tex.ctypes.data,
            params[i:].ctypes.data,
            j - i,
            ss,
            out[i:].ctypes.data,
            118.0 if cylindrical else 160 * 112 / 168,
            int(cylindrical),
            *extra,
        )

    if replay is not None:
        # Include the exact sector state at the time the game drew this view.
        # Consecutive views with the same active heights can share one call.
        assert heights.shape == (len(poses), len(sect), 2)
        start = 0
        for end in range(1, len(poses) + 1):
            if end == len(poses) or not np.array_equal(heights[start], heights[end]):
                sect[:, :2] = heights[start]
                batch(start, end)
                start = end
        return out
    batch(0, len(poses))
    if group == "audit":
        assert len(poses) == 123
        i = labels.index("door-open")
        sect[4, 1] = 88
        batch(i, i + 1)
    # Explicit-width trials must leave the desktop training inputs intact.
    if cylindrical or rays:
        return out
    np.savez(D / f"{group}-source.npz", rgb=out, groups=labels, poses=params)
    print(group, len(poses), flush=True)


def compile_projection():
    path = D / "projector.dylib"
    subprocess.run(
        [
            "clang++",
            "-std=c++17",
            "-O3",
            "-fPIC",
            "-shared",
            str(HERE / "projector.cpp"),
            "-o",
            str(path),
        ],
        check=True,
    )
    return ct.CDLL(str(path.resolve()))


if __name__ == "__main__":
    library = compile_projection()
    for g in sys.argv[1:] or ["audit", "entry", "computer", "zigzag", "stairs", "walk"]:
        render(g, 2, library)
