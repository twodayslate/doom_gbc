"""Compare unpublished native draws with decoded records. Keep hooks out of timing tests."""

import struct
import sys
import numpy as np
from inspect_views import rom
from project import OUT, RAYS, REGIONS
from scene import Camera, hook, m
from transition_test import output
from test_ledge_crossing import run


def decoder(ref, records, dense, refine=None):
    heights = [5, 4, 5] if dense else [4, 3, 3, 4]
    angles = np.array([4, 16, 24, 30] if dense else range(0, 36, 6))
    scale = np.cos(angles * np.pi / 128)
    factor = scale[
        np.argmin(np.abs(np.cos(RAYS[:, None] * np.pi / 128) - scale), axis=1)
    ]

    def expected(r, i, yaw, bearings=None):
        unit = 4 if dense else 2
        if bearings is None:
            bearings = ((yaw + RAYS + unit // 2) % 256) // unit
        record = records[i, bearings]
        cols = np.repeat(record[:, : len(heights)], heights, axis=1)
        cell = ref["book"][np.arange(14), cols]
        if "planes" in ref:
            x = np.arange(20)[:, None]
            y = np.arange(14)
            plane = ref["planes"][y // 8, x + 32 * (y % 8)]
            cell = np.where(
                cell == 255,
                plane,
                np.where(cell >= 128, cell + ((x + yaw // 4) % 4), cell),
            )
        geo = ref["packed"].T[record[:, 3]] if dense else record[:, 4:]
        dist = (np.rint(geo[:, :2] * factor[:, None]).clip(1, 255) * 4).astype("<u2")
        clip = geo[:, 2]
        result = [
            *map(bytes, ref["nums"][cell]),
            *map(bytes, ref["attrs"][cell]),
            dist.tobytes(),
            bytes([int(clip.any())]),
            (clip != 0).astype("u1").tobytes(),
        ]
        for k, t in enumerate(clip):
            if t:
                result.extend(
                    [bytes([127 + (int(t) >> 7)]), bytes([geo[k, 3], t & 127])]
                )
        if refine:
            refine(r, record, ref, result)
        return result

    return expected


def sample(name, refine=None, regions=REGIONS):
    dense = name.startswith("dense") or refine is not None
    ref = dict(np.load(OUT / (name + ".npz")))
    poses = (
        ref["poses"]
        if refine
        else np.load(OUT / ("dense.npz" if dense else "rays.npz"))["poses"]
    )
    data = ref["records"][ref["index"]] if refine else ref["data"]
    records = data.reshape(len(poses), 64 if dense else 128, -1)
    expected = decoder(ref, records, dense, refine)
    cases = [(*map(int, p), i, i * 43 % 256) for i, p in enumerate(poses)]
    for _, x, y, w, h in regions:
        i = np.argmin(((poses[:, :2] - [x + w * 8, y + h * 8]) ** 2).sum(1))
        cases.extend((*map(int, poses[i]), i, j) for j in range(256))

    def validate(r, i, yaw):
        a, b = output(r), expected(r, i, yaw)
        if a != b:
            k = next(k for k, (f, g) in enumerate(zip(a, b)) if f != g)
            raise ValueError((k, a[k].hex(), b[k].hex()))

    drive(name, cases, validate)
    print(
        name,
        len(poses),
        f"poses, 256 headings at each of {len(regions)} points,",
        len(cases),
        "native draws matched",
        flush=True,
    )


def drive(name, cases, validate):
    camera = Camera(rom(name), m, 1, sound=True, readiness_refreshes=900)
    g = camera.view(1856, 1616, 192, 5, hidden=range(m.objects))
    g.button_press("right")
    g.tick(12, False)
    j = 0
    pending = False
    errors = []
    misses = []

    def begin(r):
        nonlocal pending
        if j >= len(cases) or errors:
            return
        x, y, sec, i, yaw = cases[j]
        r[0xC182:0xC186] = list(struct.pack("<HH", x, y))
        r[0xC197] = yaw
        r[0xC1AF] = sec
        pending = True

    def live(r):
        if pending:
            misses.append(j)

    def done(r):
        nonlocal pending, j
        if not pending:
            return
        pending = False
        try:
            validate(r, *cases[j][3:])
        except Exception as e:
            errors.append((cases[j], repr(e)))
        j += 1

    hook(g, 0xEB7A9C, begin)
    hook(g, "_render_source_bsp", live)
    hook(g, "_project_masked_faces", done)
    try:
        for _ in range(len(cases)):
            g.tick(12, False)
            if errors or j == len(cases):
                break
        assert j == len(cases) and not errors, (j, errors[:2])
        expected = [k for k, case in enumerate(cases) if name == "v84" or case[3] == -1]
        assert misses == expected, (name, len(misses), len(expected))
    finally:
        g.stop(save=False)


def crossovers(name):
    # Alternate a hit and a miss on either side of the entry strip.
    cases = [
        (x, y, int(m.grid[y // 16, x // 16]), -1 if x < 1792 else -2, angle)
        for y in [1160, 1304, 1496]
        for angle in range(2, 256, 4)
        for x in (1800, 1784)
    ]
    frames = []

    def collect(r, i, yaw):
        frames.append(output(r))

    drive("v84", cases, collect)
    base = frames[1::2]
    frames.clear()
    drive(name, cases, collect)
    assert frames[1::2] == base
    assert any(a != b for a, b in zip(frames[::2], base))
    print(name, len(base), "first live draws matched v84", flush=True)


def shutter(name):
    camera = Camera(rom(name), m, 1, sound=True, readiness_refreshes=900)
    g = camera.view(2288, 496, 0, 5)
    live = []

    def fallback(r):
        live.append((r[0xC521], r[0xC1B1]))

    hook(g, "_render_source_bsp", fallback)
    try:
        assert g.memory[0xC521] == 0
        g.button("b", 9)
        g.tick(120, True)
        assert g.memory[0xC521] > 0 and len(set(live)) > 2, live[:12]
        assert not g.memory[0xCD18]
        print(name, len(set(live)), "live door states", flush=True)
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    for name in sys.argv[1:] or ["view80", "dense80"]:
        sample(name)
        crossovers(name)
        shutter(name)
        run(OUT / (name + ".gbc"))
