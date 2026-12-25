"""Independent offline panorama renderer for the supplied Hangar fixture.
Project original finite linedefs through the near and far sector openings.
All distances are in source world units and the renderer has no v84 pixel inputs.
"""

from pathlib import Path
import sys
import math
import struct
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scene-tiles"))
from scene import m, wad, ROOT
from test_walls import level_chunks

OUT = ROOT / "build/panorama"
OUT.mkdir(exist_ok=True, parents=True)
ROOM = (37, 38, 39, 40)
X0, Y0 = 1504, 880
XCOUNT, YCOUNT = 40, 50
AREA = m.grid[Y0 // 16 : Y0 // 16 + YCOUNT, X0 // 16 : X0 // 16 + XCOUNT]
FLOOR, CEIL, WATER, COPPER, POST, OVER, DOOR, STEEL, STEP, ACID, SIDE, LAMP, DARK, SHADOW_POST = (
    range(14)
)


def poses():
    # Sample interior centers away from walls. Do not push the player's position
    # toward the sample. The game still resolves motion on its original grid.
    out = {}
    for j, i in np.argwhere(np.isin(AREA, ROOM)):
        i, j = int(i), int(j)
        out[j * XCOUNT + i] = (X0 + 16 * i + 8, Y0 + 16 * j + 8, int(AREA[j, i]))
    return out


def walls():
    side = list(struct.iter_unpack("<hh8s8s8sH", level_chunks(wad, 1, 1)["SIDEDEFS"]))
    seg = []
    for i, (*_, r, l) in enumerate(m.lines):
        x, y, dx, dy = (int(k) for k in m.edges[:4, i])
        if min(x, x + dx) > 3110 or max(x, x + dx) < 480 or min(y, y + dy) > 2670:
            continue
        a = side[r][-1]
        b = side[l][-1] if l != 65535 else a
        lo, hi = m.sectors[a][:2]
        l2, h2 = m.sectors[b][:2]
        if l != 65535 and lo == l2 and hi == h2:
            continue
        tex = side[r][4].rstrip(b"\0")
        mat = (
            POST
            if tex.startswith(b"BROWN")
            else DOOR
            if tex.startswith(b"DOOR")
            else LAMP
            if tex.startswith(b"LITE")
            else STEEL
            if tex.startswith((b"METAL", b"COMPUT", b"STONE"))
            else SIDE
            if abs(dx) < abs(dy)
            else COPPER
        )
        seg.append((x, y, dx, dy, a, b, l == 65535 or max(lo, l2) >= min(hi, h2), mat))
    return np.array(seg, np.float32).T


def trace(points, count=64, focal=101, shade=False):
    # Half-bin centers put the forward direction at the exact middle of the LCD.
    angles = (np.arange(count) + 0.5) * (math.tau / count)
    cs, sn = np.cos(angles).astype("f"), np.sin(angles).astype("f")
    u, v, du, dv, a, b, solid, material = walls()
    floor = np.array([r[0] for r in m.sectors])
    ceil = np.array([r[1] for r in m.sectors])
    tile = np.array(
        [
            WATER if r[2].startswith(b"FLAT14") else ACID if r[2].startswith(b"NUKAGE") else FLOOR
            for r in m.sectors
        ]
    )
    a = a.astype(int)
    b = b.astype(int)
    ypix = np.arange(2, 112, 4)[None, :]
    out = []
    for start in range(0, len(points), 32):
        xx, yy, zone = np.array(points[start : start + 32]).T
        px, py, sector = (np.repeat(q, count) for q in (xx, yy, zone))
        n = len(px)
        rx, ry = (np.tile(q, len(xx))[:, None] for q in (cs, sn))
        cross = rx * dv - ry * du
        xf = u - px[:, None].astype("f")
        yf = v - py[:, None].astype("f")
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (xf * dv - yf * du) / cross
            f = (xf * ry - yf * rx) / cross
        good = (t > 0.01) & (t < 1020) & (f >= 0) & (f <= 1) & (abs(cross) > 0.00001)
        t[~good] = 4096
        # Front to back, ignoring lines outside the visible portal chain.
        indices = np.argpartition(t, 15, axis=1)[:, :16]
        indices = np.take_along_axis(
            indices, np.argsort(np.take_along_axis(t, indices, axis=1), axis=1), axis=1
        )
        rows = np.arange(n)
        buf = np.full((n, 28), -1, np.int8)
        depth = np.full(n, 1020.0, np.float32)
        foot = np.zeros(n, dtype=np.uint8)
        lip = np.zeros(n, dtype=np.uint8)
        ledge = np.zeros(n, dtype=np.uint8)
        eye = floor[sector] + 41
        live = np.ones(n, bool)
        for k in range(16):
            idx = indices[:, k]
            z = t[rows, idx]
            valid = live & (z < 1020)
            if not valid.any():
                break
            front = sector
            back = np.where(a[idx] == front, b[idx], a[idx])
            # Set the ceiling and floor by projecting the actual near sector.
            scale = focal / np.maximum(z, 1)
            fp = 56 + (eye - floor[front]) * scale
            cp = 56 + (eye - ceil[front]) * scale
            face = material[idx].astype(int)
            if shade:
                # Preserve the direction of the post face and distance to the
                # back wall in the training images. No room-specific picks.
                face[(face == POST) & (dv[idx] == 0)] = SHADOW_POST
                face[((face == COPPER) & (z > 420)) | ((face == SIDE) & (z > 610))] = STEEL
            stop = valid & (solid[idx] != 0)
            open_lines = valid & ~stop
            fl = 56 + (eye - floor[back]) * scale
            cl = 56 + (eye - ceil[back]) * scale
            exposed = (buf < 0) & valid[:, None]
            mask = exposed & (ypix >= fp[:, None])
            np.copyto(buf, tile[front, None], where=mask, casting="unsafe")
            buf[exposed & (ypix <= cp[:, None])] = CEIL
            remains = exposed & (buf < 0)
            np.copyto(buf, face[:, None], where=remains & stop[:, None], casting="unsafe")
            buf[remains & open_lines[:, None] & (ypix >= fl[:, None])] = STEP
            buf[remains & open_lines[:, None] & (ypix <= cl[:, None])] = OVER
            # One clipping plane is sufficient for the tallest visible bottom
            # edge on this bounded trial. Store the source floor and screen cap.
            candidate = np.minimum(fp, fl)
            selected = (
                open_lines
                & (floor[front] != floor[back])
                & (candidate < 112)
                & ((foot == 0) | (candidate < lip))
            )
            lip[selected] = np.clip(np.rint(candidate[selected]), 0, 112).astype(np.uint8)
            ledge[selected] = np.clip(np.rint(z[selected] / 4), 1, 255).astype(np.uint8)
            foot[selected] = 128 + np.maximum(floor[back[selected]], floor[front[selected]]) // 8
            depth[stop] = z[stop]
            live = valid & ~stop
            sector = np.where(open_lines, back, front)
        buf[buf < 0] = DARK
        out.append((buf, depth, foot, lip, ledge))
    return [np.concatenate(q) for q in zip(*out)]


if __name__ == "__main__":
    p = poses()
    buf, z, ft, lp, ld = trace(list(p.values()))
    print(
        len(p),
        "points,",
        len(z),
        "columns,",
        len(np.unique(buf, axis=0)),
        "different material profiles, far",
        sum(z == 1020),
    )
    np.savez(
        OUT / "traces.npz", ids=list(p), poses=list(p.values()), buf=buf, z=z, ft=ft, lp=lp, ld=ld
    )
