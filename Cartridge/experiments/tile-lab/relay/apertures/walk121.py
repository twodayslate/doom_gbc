"""Measure pressing B and walking through each leaf with actors left active."""

from hashlib import sha256

import numpy as np
from bench121 import HZ, OUT, POSES, ROMS, base
from columns102 import save


def walk(rom, tag):
    c = base.grid.camera(rom)
    g = c.gb
    m = g.memory
    try:
        for sector, cameras in POSES.items():
            for side, pose in enumerate(cameras):
                c.view(*pose, base.grid.VIEW_SHARED)
                page = m[0xFF40] & 8
                changes = []
                last = g.screen.ndarray[:112, :, :3].copy()
                pending = False
                g.button("b", delay=16)
                for tick in range(1, 122):
                    if tick == 25:
                        g.button_press("up")
                    if tick == 121:
                        g.button_release("up")
                    g.tick(1, True)
                    assert not base.queue_state(g)["overflow"]
                    if pending:
                        world = g.screen.ndarray[:112, :, :3]
                        if not np.array_equal(world, last):
                            changes.append(tick - 1)
                        last[:] = world
                    pending = m[0xFF40] & 8 != page
                    if pending:
                        page ^= 8
                x, y = base.position(g)
                dx, dy = x - pose[0], y - pose[1]
                advanced = (dx, dy, -dx, -dy)[pose[2] // 64]
                yield dict(
                    build=tag,
                    sector=sector,
                    side=side,
                    x=pose[0],
                    y=pose[1],
                    yaw=pose[2],
                    end_x=x,
                    end_y=y,
                    advance=advanced,
                    refreshes=120,
                    changes=len(changes),
                    fps=round(len(changes) * HZ / 120, 3),
                    max_gap=int(max(np.diff([0, *changes, 120]))),
                    sha256=sha256(rom).hexdigest(),
                )
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    rows = []
    for tag, path in ROMS.items():
        for r in walk(path.read_bytes(), tag):
            rows.append(r)
            print(
                tag,
                r["sector"],
                r["side"],
                r["advance"],
                r["fps"],
                r["max_gap"],
                flush=True,
            )
    save(OUT / "walk.csv", rows)
