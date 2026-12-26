"""Reproject the 20 camera rays between the existing angular samples."""

from pathlib import Path
import sys
import numpy as np
import cart
from build import World
from project import OUT
import world_atlas

HERE = Path(__file__).parent
PHASE = 0x62A8


def offsets(radius, centered=False, bias=0):
    # The caller indexes with yaw + ray offset + two rounding units.
    # Compute new bearings for a ray hitting a circle about the player.
    angles = (
        (np.arange(256) - 2 + bias if centered else np.arange(128) * 2 - 1.5)
        * np.pi
        / 128
    )
    shifts = (-11, 0, 11) if centered else (-12, -4, 4, 12)
    rows = []
    for y in shifts:
        for x in shifts:
            theta = np.arctan2(y + radius * np.sin(angles), x + radius * np.cos(angles))
            rows.append(np.floor(theta * 32 / np.pi + 0.5 + 1e-10).astype(int) % 64)
    if centered:
        assert np.array_equal(rows[4], np.arange(256) // 4)
    return np.array(rows, dtype="u1")


def axes(cells):
    rows = {y for y, x in cells}
    cols = {x for y, x in cells}
    if len(cells) != len(rows) * len(cols):
        return 0
    return 32 + 128 * (len(cols) == 2) + 64 * (len(rows) == 2)


class Glide(World):
    view_pointer = f"call {PHASE}"

    def __init__(self, centered):
        super().__init__()
        self.centered = centered
        self.fetch_flags = f"#define REPROJECT 1\n#define CENTERED {int(centered)}\n"

    def install(self, put, a):
        helper = cart.link.work / "phase.c"
        helper.write_text(
            (HERE / ("center.c" if self.centered else "phase.c")).read_text()
        )
        code = cart.link.compile_code(helper, PHASE)
        assert PHASE + len(code) <= 0x6300
        put(255, PHASE, code)

        def prefix(put, pools):
            assert pools[306] == 0x4000
            table = a["remap"].tobytes()
            put(306, 0x4000, table)
            pools[306] += len(table)

        def descriptor(desc, locations):
            bank, lo, hi, flag = desc
            assert (hi & 192) == 64 and not flag & 32
            mode = 0 if flag & 128 else axes(locations)
            if self.centered and mode == 32:
                mode = 0
            return bytes([bank, lo, (hi & 63) | (mode & 192), flag | (mode & 32)])

        if not world_atlas.install(
            a, put, self.radius, prefix=prefix, descriptor=descriptor
        ):
            raise ValueError("Not enough space for ray correction tables")
        return len(a["index"]), a["records"]


def build(name, radius=176, edges=False, centered=False, bias=0, spans=False):
    src = dict(np.load(OUT / "Relief.npz"))
    if edges:
        from contours import refine

        refine(src)
    if spans:
        from boundary import fit

        fit(src)
    if radius:
        src.update(
            remap=offsets(radius, centered, bias),
            radius=radius,
            centered=centered,
            bias=bias,
        )
    np.savez(OUT / (name + ".npz"), **src)
    cart.build(80, name, Glide(centered) if radius else World())


if __name__ == "__main__":
    if "--all" in sys.argv:
        for r in (120, 176, 224):
            build("Arc" + str(r), r)
        for r in (176, 224, 272, 320, 384):
            build("Center" + str(r), r, centered=True)
            build("Even" + str(r), r, centered=True, bias=0.5)
    build("EdgesOnly", 0, edges=True, spans=True)
    build("Glide", 272, edges=True, centered=True, spans=True)
