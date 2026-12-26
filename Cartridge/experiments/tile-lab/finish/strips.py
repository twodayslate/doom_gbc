"""Check the assembly strip pass against a direct projection on native planes."""

import numpy as np
from command_history import symbols_for
from measure90 import camera, VIEW_SHARED
from native import read

CODE = "../src/states/wall_views.c"
PROFILES = read(CODE, "shared_materials")
RAYS = read(CODE, "rays").astype("i2")
ANGLES = read("wall_views.inc", "wall_angles").reshape(3, 256)


def frame(m):
    return np.array([m[i : i + 448] for i in (0xD000, 0xD200)], "u1").reshape(2, 14, 32)


def reference(m):
    data = frame(m)
    direction = (m[0xC197] + RAYS) & 255
    ptr = np.array(m[0xD480:0xD4A8], "u1").view("<u2")
    for x, heading in enumerate(direction):
        face = m[0xD4E0 + x]
        if not face:
            continue
        z = face & 127
        scale = 0 if z < 34 else 1 if z < 64 else 2
        base = int(PROFILES[m[0xD4A8 + x] + scale])
        side = face & 128
        if not base or (base == 16 and side and heading < 128):
            continue
        u = m[0xD4C0 + x]
        if base == 80:
            if not side:
                continue
            start = base + ((u >> 1) & 12)
        else:
            angle = heading + 4 + (64 if side else 0)
            start = base + int(ANGLES[scale, (angle & 248) | ((u >> 3) & 7)])
        p = int(ptr[x])
        a = m[1 if p & 0x1000 else 3, p : p + 28]
        for y, (upper, lower) in enumerate(zip(a[::2], a[1::2], strict=True)):
            if upper in (1, 3, 4, 5) and lower in (4, 5):
                data[0, y, x] = start + y % 4
                data[1, y, x] &= 7
    return data


def check(path):
    syms = symbols_for(path)
    c = camera(path.read_bytes())
    g = c.gb
    pending = []
    errors = []
    draws = 0

    def hook(begin):
        nonlocal draws
        if errors:
            return
        try:
            if begin:
                assert not pending
                pending.append(reference(g.memory))
            else:
                np.testing.assert_array_equal(
                    frame(g.memory), pending.pop(), err_msg=f"Strip draw {draws}"
                )
                draws += 1
        except Exception as e:
            errors.append(e)

    try:
        for name, enter in [("_draw_wall_views", True), ("_draw_shared_tiles", False)]:
            g.hook_register(*divmod(syms[name], 65536), hook, enter)
        for x, y in [(2931, 518), (1856, 1616), (3824, 1278), (1205, 1232)]:
            for yaw in range(0, 256, 8):
                c.view(x, y, yaw, VIEW_SHARED)
                if errors:
                    raise errors[0]
                assert not pending
        assert draws >= 128
        print(draws, "strip passes matched")
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    check(Path(sys.argv[1]))
