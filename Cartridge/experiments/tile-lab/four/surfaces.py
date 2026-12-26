"""Sub-tile boundary and wall slope ablations, with no camera coordinates."""

from functools import lru_cache
from pathlib import Path
import subprocess
import numpy as np
from native import read, pixels
from general import index_from_lut, table

OUT = Path("build/shared-v90/four")
BANK = 248 * 16384  # add a CPU address in $4000..$7fff
ATLAS = 498 * 16384
BASE = BANK + 0x403B


@lru_cache(maxsize=1)
def asm():
    OUT.mkdir(exist_ok=True, parents=True)
    obj = OUT / "slopes.o"
    subprocess.run(
        ["rgbasm", "-Werror", "-o", obj, Path(__file__).with_name("slopes.asm")],
        check=True,
    )
    subprocess.run(
        ["rgblink", "-o", OUT / "slopes.bin", "-n", OUT / "slopes.sym", obj], check=True
    )
    return (OUT / "slopes.bin").read_bytes()


def plan(height):
    """Map each pair of distance codes to an offset on the wall.

    Use 24 units for panel seams and 41 for the floor. Match the 80 * 4/3 vertical focal length of the native bands.
    """
    depth = np.r_[4 * np.arange(64), np.arange(256, 512, 8), np.arange(512, 1024, 16)]
    return np.minimum(
        np.rint(height * 80 * 4 / 3 / depth.reshape(64, 2).mean(1)), 56
    ).astype("u1")


def lines(buf, ids):
    # Two line phases, reflected on either axis for other quadrants.
    for index, phase in [(101, 1), (159, 3)]:
        assert not np.any(ids % 240 == index)
        yy, xx = np.mgrid[:8, :8]
        ink = (yy != phase + (xx >= 4)).astype("u1")
        pos = ATLAS + 16 * index
        buf[pos : pos + 16] = np.packbits(np.stack([ink, ink * 0], axis=1)).tobytes()
    # Index ranges 0..7 horizontal, 8..15 rising, 16..23 reserved,
    # 24..31 falling. Flip Y above eye level in the ASM.
    flat = np.array([4, 196, 198, 200, 200 + 480, 198 + 480, 196 + 480, 4 + 480])
    diag = np.repeat([101, 159, 159 + 720, 101 + 720], 2)
    for p, k in [(0, 3), (1, 2), (2, 0), (3, 4), (5, 0)]:
        variants = np.r_[
            flat, diag, flat, diag + np.where((diag // 240) % 2, -240, 240)
        ]
        ids[256 * p : 256 * p + 32] = k * 960 + variants


def boundaries(ids):
    # Direct color pairs with a boundary at each possible sub-tile scanline.
    # Existing shared slots 4..16 and 46..58 contain the ordered cuts.
    for page, k in [(1, 2), (5, 0)]:
        ids[page * 256 + 32 : page * 256 + 40] = k * 960 + np.r_[1, 4:18:2]
    ids[256 + 40 : 256 + 48] = 2 * 960 + np.r_[2, 46:60:2]
    # Respect the native step nosing at local row 3 or 7, including
    # the shadow on the next scanline, instead of averaging both bands.
    for code, pattern in [(0x931, 218), (0x913, 4 + 480), (0x942, 28)]:
        ids[code - 512] = 1920 + pattern
    # The existing 256-way coast fitter knows each tile's left, right,
    # above and below wet/dry samples. Quantize its diagonal silhouette
    # separately from the material, preserving a single-pixel shadow.
    from native import projected
    from encode import variants

    target = projected()[0].reshape(256, 8, 8)
    pat = (
        variants(pixels(read("shared_atlas.inc", "shared_atlas")[:3840]))
        .reshape(-1, 8, 8)
        .astype("f")
    )
    for tile in set(map(int, read("fast_detail.inc", "relief_edges"))):
        if not 207 <= tile <= 232:
            continue
        goal = target[tile].astype("f")
        goal[goal == 3] = 2
        # Thin only the shadow, preserving the high side of the contour.
        mask = (goal == 0) & (np.roll(goal, 1, axis=0) == 0)
        mask[0] = False
        goal[mask] = 1
        err = ((goal - pat) ** 2).sum((1, 2))
        for axis in [1, 2]:
            err += 0.35 * (
                (np.diff(goal, axis=axis - 1) - np.diff(pat, axis=axis)) ** 2
            ).sum((1, 2))
        err[np.isin(np.arange(960) % 240, [101, 159])] = np.inf
        for page, palette in [(0, 3), (1, 2)]:
            ids[page * 256 + tile] = palette * 960 + err.argmin()


def install(buf, slopes=False, edges=False):
    orig = read("shared_cells.inc", "shared_cells").reshape(2, -1)
    assert buf[BASE : BASE + 6144] == orig.tobytes()
    ids = index_from_lut(orig)
    if edges:
        boundaries(ids)
    if slopes:
        lines(buf, ids)
    buf[BASE : BASE + 6144] = table(ids).tobytes()
    if slopes or edges:
        # Bank 1 surface IDs 144..223 do not exist in the input
        # vocabulary. Verify this for all material profiles and pair rows.
        raw = read("fast_color_data.inc", "fast_pairs")[176:].reshape(-1, 5, 256)
        for i, j in [(0, 1), (2, 1), (2, 3), (4, 3)]:
            v = raw[:, i][raw[:, j] & 8 != 0]
            assert not ((v >= 144) & (v < 224)).any()
        code = asm()
        regions = [(0x405B, 0x406A), (0x4A11, 0x4A19)]
        hook = 0x405E if slopes and edges else 0x405B if slopes else 0x4064
        buf[BANK + 0x4003 : BANK + 0x4005] = bytes([0x18, hook - 0x4005])
        if slopes:
            regions.extend([(0x49CB, 0x4A1B), (0x4ACB, 0x4B1B), (0x48CB, 0x491B)])
            buf[BANK + 0x46CB : BANK + 0x470B] = plan(24).tobytes()
        if edges:
            regions.extend([(0x52CB, 0x531B), (0x55CB, 0x561B)])
            buf[BANK + 0x53CB : BANK + 0x540B] = plan(41).tobytes()
        for a, b in regions:
            buf[BANK + a : BANK + b] = code[a:b]
