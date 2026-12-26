"""Trace source geometry for a five-region, free-heading cartridge experiment.
Materials are classified by metadata. The generator never reads reference pictures.
"""

from pathlib import Path
import math
import os
import struct

import numpy as np
from scene import m, wad
from test_walls import level_chunks

OUT = Path("build/split-view")
DENSE = os.getenv("DENSE") == "1"
PREFIX = "dense" if DENSE else "view"
BEARINGS = 64 if DENSE else 128
HEIGHTS = (5, 4, 5) if DENSE else (4, 3, 3, 4)
RAYFILE = OUT / ("dense.npz" if DENSE else "rays.npz")
# The bounds define the storage budget only. Each eligible cell supports a
# full turn. There is no camera route, input script or per-room artwork here.
REGIONS = [
    ("entry", 1792, 1072, 8, 36),
    ("stairs", 864, 1184, 24, 6),
    ("door", 2160, 416, 10, 10),
    ("computer", 2816, 336, 14, 12),
    ("crossing", 3664, 1184, 16, 12),
]
(
    FLOOR,
    CEIL,
    STEEL,
    SIDE,
    WOOD,
    POST,
    ALLOY,
    STEP,
    OVER,
    POOL,
    TOXIC,
    PATH,
    DOOR,
    LAMP,
    CONSOLE,
    SHADOW,
) = range(16)
HORIZON = 56
FOCAL = 108
RAYS = np.array(
    [
        -31,
        -29,
        -26,
        -23,
        -20,
        -17,
        -14,
        -10,
        -6,
        -2,
        2,
        6,
        10,
        14,
        17,
        20,
        23,
        26,
        29,
        31,
    ]
)


def points():
    for _, x, y, w, h in REGIONS:
        for row in range(h):
            for col in range(w):
                i, j = x // 16 + col, y // 16 + row
                if not m.open[j, i]:
                    yield None
                    continue
                for dy in (4, 12) if DENSE else (8,):
                    for dx in (4, 12) if DENSE else (8,):
                        yield (i * 16 + dx, j * 16 + dy, int(m.grid[j, i]))


def surface(name, dx, dy):
    if name.startswith(b"LITE"):
        return LAMP
    if name.startswith(b"DOOR"):
        return DOOR
    if name.startswith(b"COMP"):
        return CONSOLE
    if name.startswith(b"SUPPORT"):
        return POST
    if name.startswith(b"BROWNGR"):
        return SHADOW
    if name.startswith(b"BROWN"):
        return WOOD if dx else POST
    if name.startswith(b"STAR"):
        return ALLOY if abs(dx) > abs(dy) else SIDE
    return STEEL if abs(dx) > abs(dy) else SIDE


def lines(sectors=None):
    sectors = m.sectors if sectors is None else sectors
    side = list(struct.iter_unpack("<hh8s8s8sH", level_chunks(wad, 1, 1)["SIDEDEFS"]))
    records = []
    for i, (*_, r, left) in enumerate(m.lines):
        x, y, dx, dy = map(int, m.edges[:4, i])
        a = side[r][-1]
        b = side[left][-1] if left != 65535 else a
        low, hi = sectors[a][:2]
        low2, hi2 = sectors[b][:2]
        if (
            left != 65535
            and low == low2
            and hi == hi2
            and sectors[a][2:4] == sectors[b][2:4]
        ):
            continue
        sealed = left == 65535 or max(low, low2) >= min(hi, hi2)
        mat = surface(side[r][4].rstrip(b"\0"), dx, dy)
        if left != 65535 and sealed:
            mat = (
                DOOR
                if (m.native[a][3] & 1 or m.native[b][3] & 1 or b"DOOR" in side[r][2])
                else STEEL
            )
        records.append((x, y, dx, dy, a, b, int(sealed), mat))
    return np.array(records, dtype=np.float32).T


def trace(pos, *, sectors=None, watch=None, bearings=512):
    sectors = m.sectors if sectors is None else sectors
    # Default to two samples per yaw unit. Nearest crossings first, through variable-height
    # portals. Depth and the nearest rising floor remain separate from the image.
    t = (np.arange(bearings) + 0.01) * (math.tau / bearings)
    rx, ry = (np.tile(a, len(pos)).astype("f")[:, None] for a in (np.cos(t), np.sin(t)))
    x, y, sec = (np.repeat(col, bearings) for col in np.array(pos).T)
    heights = np.array([s[:2] for s in sectors])
    floors, ceilings = heights.T
    mats = np.array(
        [
            POOL
            if s[2].startswith(b"FLAT14")
            else TOXIC
            if s[2].startswith(b"NUK")
            else PATH
            if s[2].startswith(b"FLOOR5")
            else FLOOR
            for s in m.sectors
        ]
    )
    ax, ay, dx, dy, front, back, solid, paint = lines(sectors)
    near = (
        (np.minimum(ax, ax + dx) < x.max() + 1024)
        & (np.maximum(ax, ax + dx) > x.min() - 1024)
        & (np.minimum(ay, ay + dy) < y.max() + 1024)
        & (np.maximum(ay, ay + dy) > y.min() - 1024)
    )
    ax, ay, dx, dy, front, back, solid, paint = (
        a[near] for a in (ax, ay, dx, dy, front, back, solid, paint)
    )
    front, back, paint = (a.astype(int) for a in (front, back, paint))
    ux, uy = ax - x[:, None].astype("f"), ay - y[:, None].astype("f")
    div = rx * dy - ry * dx
    with np.errstate(divide="ignore", invalid="ignore"):
        distance = (ux * dy - uy * dx) / div
        fraction = (ux * ry - uy * rx) / div
    keep = (
        (distance > 0.01)
        & (distance < 1020)
        & (fraction >= 0)
        & (fraction < 1)
        & (np.abs(div) > 0.00001)
    )
    distance[~keep] = 4096
    limit = min(24, distance.shape[1])
    order = np.argpartition(distance, limit - 1, axis=1)[:, :limit]
    order = np.take_along_axis(
        order, np.argsort(np.take_along_axis(distance, order, axis=1), axis=1), axis=1
    )
    n = len(x)
    rr = np.arange(n)
    eye = floors[sec] + 41
    buf = np.full((n, 56), 255, np.uint8)
    z = np.full(n, 255, np.uint8)
    cap = np.zeros(n, np.uint8)
    foot = np.zeros(n, np.uint8)
    lip = np.zeros(n, np.uint8)
    visible = np.ones(n, bool)
    sy = np.arange(1, 112, 2)[None, :]
    for idx in order.T:
        d = distance[rr, idx]
        live = visible & (d < 1020)
        if not live.any():
            break
        nxt = np.where(front[idx] == sec, back[idx], front[idx])
        ratio = FOCAL / np.maximum(d, 1)

        def height(h):
            return HORIZON + (eye - h) * ratio

        bot, top = height(floors[sec]), height(ceilings[sec])
        farbot, fartop = height(floors[nxt]), height(ceilings[nxt])
        free = (buf == 255) & live[:, None]
        np.copyto(
            buf, mats[sec, None], where=free & (sy >= bot[:, None]), casting="unsafe"
        )
        buf[free & (sy <= top[:, None])] = CEIL
        free &= buf == 255
        if watch is not None:
            # Tag the actual first contact, including a door that closes
            # the view of another door farther down the same sightline.
            watch(idx, live & free.any(axis=1), front, back)
        stop = live & (solid[idx] != 0)
        passed = live & ~stop
        color = paint[idx]
        np.copyto(buf, color[:, None], where=free & stop[:, None], casting="unsafe")
        # Distinguish a low riser, a pool curb and a raised platform. A
        # repeated outline all the way down a wall creates phantom stairs.
        rise = floors[nxt] - floors[sec]
        short = (rise <= 24) & (mats[sec] != TOXIC) & (mats[sec] != POOL)
        riser = free & passed[:, None] & (sy >= farbot[:, None])
        face = np.where(short, WOOD, np.where(mats[sec] == TOXIC, SHADOW, SIDE))
        np.copyto(buf, face[:, None], where=riser, casting="unsafe")
        buf[riser & short[:, None] & (sy < (farbot + 2)[:, None])] = STEP
        # Keep the sill of an elevated opening distinct from the wall below.
        buf[riser & (rise > 24)[:, None] & (sy < (farbot + 6)[:, None])] = WOOD
        buf[riser & (rise > 24)[:, None] & (sy < (farbot + 2)[:, None])] = STEP
        buf[free & passed[:, None] & (sy <= fartop[:, None])] = OVER
        edge = np.minimum(bot, farbot)
        mask = (
            passed
            & (floors[sec] != floors[nxt])
            & (edge < 112)
            & ((foot == 0) | (edge < cap))
        )
        cap[mask] = np.rint(edge[mask]).clip(0, 112)
        foot[mask] = 128 + np.maximum(floors[sec[mask]], floors[nxt[mask]]) // 8
        lip[mask] = np.rint(d[mask] / 4).clip(1, 255)
        z[stop] = np.rint(d[stop] / 4).clip(1, 255)
        visible = passed
        sec = np.where(passed, nxt, sec)
    buf[buf == 255] = STEEL
    return [q.reshape(len(pos), bearings, -1) for q in (buf, z, cap, foot, lip)]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    pos = [p for p in points() if p]
    print(len(pos), "positions", flush=True)
    result = [trace(pos[i : i + 12]) for i in range(0, len(pos), 12)]
    np.savez(
        RAYFILE,
        poses=pos,
        **{
            k: np.concatenate(a)
            for k, a in zip(("image", "depth", "cap", "foot", "lip"), zip(*result))
        },
    )
