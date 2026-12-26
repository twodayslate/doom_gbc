"""Exercise the compiled directory on the emulated CPU. No timing claims use hooks."""

import struct
import sys
import numpy as np
from scene import m, hook, Camera
from project import RAYS, OUT
from inspect_views import rom
from check import decoder, output
from grid import DOORS, pos_grid
from test_ledge_crossing import run


def check(name, project=None):
    src = dict(np.load(OUT / (name + ".npz")))
    a = np.load(OUT / "world-rays.npz")
    poses, groups = pos_grid(int(a["trim"]))
    data = src["records"][src["index"]]
    decode = decoder(src, data, True, refine=getattr(project, "refine", None))
    assert ("remap" in src) == bool(project), (
        "Supply the ray projection for a reprojected cartridge"
    )
    if project:
        project.setup(src, a, poses, groups)
    variants = {
        (i, f, h): j + len(poses) for j, (i, f, _, h) in enumerate(a["changes"])
    }
    camera = Camera(rom(name), m, 1, sound=True, readiness_refreshes=900)
    gb = camera.view(1856, 1616, 192, 5, hidden=range(m.objects))
    gb.button_press("right")
    gb.tick(12, False)
    cases = []
    basecells = set()
    for start, scale, cells in groups:
        for y, x in cells:
            sec = int(m.grid[y, x])
            f = 1 << DOORS.index(sec) if sec in DOORS else 0
            basecells.add((y, x))
            for k in range(4 if scale == 8 else 1):
                dx, dy = (4 + 8 * (k % 2), 4 + 8 * (k // 2)) if scale == 8 else (8, 8)
                i = start + k
                cases.append(
                    (
                        16 * x + dx,
                        16 * y + dy,
                        sec,
                        variants[i, f, 8] if f else i,
                        f,
                        8,
                        len(cases) * 43 % 256,
                    )
                )
    assert len(basecells) == int(np.sum(m.grid != 255))
    static = len(cases)
    for (i, f, h), j in variants.items():
        if h == 8:
            cases.append((*map(int, poses[i]), j, f, h, i * 19 % 256))
    opened = len(cases) - static
    for i in (0, 1, 2, 3):
        choices = [k for k, p in enumerate(poses) if p[2] == DOORS[i]]
        k = choices[len(choices) // 2]
        for h in range(1, 9):
            for yaw in range(0, 256, 8):
                cases.append(
                    (*map(int, poses[k]), variants[k, 1 << i, h], 1 << i, h, yaw)
                )
    # Sweep every heading at evenly spaced points in the sorted table.
    for i in np.linspace(0, len(poses) - 1, 8, dtype=int):
        if poses[i, 2] not in DOORS:
            for yaw in range(256):
                cases.append((*map(int, poses[i]), i, 0, 0, yaw))
    if project:
        cases.extend(project.samples())
    print(
        len(basecells),
        "cells",
        static,
        "base checks",
        opened,
        "open variants",
        len(cases),
        "total",
        flush=True,
    )
    # Alternate live and cached draws. A distant half-open door facing
    # the camera needs a live draw. Turning away must reuse the base view.
    fallback = {}
    controls = []
    for x, y, sec, i, flag, h, yaw in cases[:static]:
        if x // 16 == 135 and y // 16 == 31 and a["mask"][i] & 1:
            controls.append((x, y, sec, i))
    assert controls
    bulk = cases
    cases = []
    for x, y, sec, i in controls:
        for addr, value in [
            (0xCDC8, 59),
            (0xC500 + 8 * 59, 11),
            (0xC500 + 8 * 70, 12),
            (0xC521, 5),
        ]:
            fallback[len(cases)] = (addr, value)
            cases.append((x, y, sec, i, 0, 0, 0))
            cases.append((x, y, sec, i, int(addr == 0xC521), 5, 128))
    for i, f, seen, h in a["changes"]:
        if h == 8 and seen & ~a["mask"][i] and f == 4 and a["mask"][i] == 4:
            k = (int(seen) & ~4).bit_length() - 1
            addr = 0xC501 + 8 * DOORS[k]
            fallback[len(cases)] = (addr, (m.native[DOORS[k]][0] + 8) & 255)
            cases.append((*map(int, poses[i]), variants[i, f, h], f, h, 0))
            cases.append((*map(int, poses[i]), i, 0, 0, 128))
            break
    assert len(fallback) > 4 * len(controls)
    if "--guards" not in sys.argv:
        cases.extend(bulk)
    errors = []
    live_draws = []
    j = 0
    pending = False

    def begin(r):
        nonlocal pending
        if j >= len(cases) or errors:
            return
        x, y, sec, i, flag, h, yaw = cases[j]
        r[0xC182:0xC186] = list(struct.pack("<HH", x, y))
        r[0xC1AF] = sec
        r[0xC197] = yaw
        r[0xC19B] = 100
        for b, d in enumerate(DOORS):
            r[0xC501 + 8 * d] = (m.native[d][0] + (h if flag == 1 << b else 0)) & 255
        if j in fallback:
            addr, value = fallback[j]
            r[addr] = value
        pending = True

    def live(r):
        if pending and j in fallback:
            live_draws.append(j)
        elif pending:
            errors.append(
                (j, cases[j], "unexpected live", bytes(r[0xD6D4:0xD6E4]).hex())
            )

    def done(r):
        nonlocal j, pending
        if not pending:
            return
        pending = False
        if j in fallback:
            addr, _ = fallback[j]
            r[addr] = {
                0xCDC8: 255,
                0xC500 + 8 * 59: 12,
                0xC500 + 8 * 70: 13,
                **{0xC501 + 8 * d: m.native[d][1] & 255 for d in DOORS},
            }[addr]
            j += 1
            return
        x, y, _, i, flag, h, yaw = cases[j]
        bearings = project(x, y, i, yaw) if project else ((yaw + RAYS + 2) % 256) // 4
        expected = data[i, bearings]
        actual = bytes(r[0xD700:0xD750])
        if actual != expected.tobytes():
            errors.append((j, cases[j], expected.tobytes().hex(), actual.hex()))
        result = output(r)
        target = decode(r, i, yaw, bearings)
        if result != target:
            errors.append(
                (
                    j,
                    cases[j],
                    "tile, depth or clip",
                    next(
                        (k for k, (a, b) in enumerate(zip(result, target)) if a != b),
                        -1,
                    ),
                )
            )
        if r[0xCD18]:
            errors.append((j, "overflow"))
        j += 1

    hook(gb, 0xEB7A9C, begin)
    hook(gb, "_render_source_bsp", live)
    hook(gb, "_project_masked_faces", done)
    try:
        for _ in range(len(cases) + 25):
            gb.tick(20, False)
            if errors or j >= len(cases):
                break
        assert not errors and j == len(cases), (
            j,
            errors[:2],
            pending,
            live_draws[:10],
            hex(gb.register_file.PC),
        )
    finally:
        gb.stop(save=False)
    assert live_draws == list(fallback), live_draws
    print(
        j - len(fallback),
        "cached draws matched, including",
        len(fallback),
        "returns from live rendering",
        flush=True,
    )


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "Relief"
    check(name)
    run(OUT / (name + ".gbc"))
