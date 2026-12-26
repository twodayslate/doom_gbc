"""Repeat the three height-heavy controller routes from nearby headings."""

from statistics import mean

import bench93
from compare_single import ROUTES
from measure90 import VIEW_SHARED, camera, measure


def run():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    rows = []
    variants = {**bench93.ROMS, "writer": bench93.OUT / "writer.gbc"}
    with bench93.experiment():
        for label, path in variants.items():
            rom = path.read_bytes()
            for name in ("climb-offset", "walkway-offset", "combat-offset"):
                (x, y, yaw), keys, count = ROUTES[name]
                speeds = []
                for offset in (-4, -2, -1, 0, 1, 2, 4):
                    heading = (yaw + offset) % 256
                    c = camera(rom)
                    try:
                        result = measure(
                            c.view(x, y, heading, VIEW_SHARED), keys, count
                        )
                    finally:
                        c.gb.stop(save=False)
                    assert result["end_mode"] == 1 and not result["overflow"]
                    assert result["frames"] == count
                    rows.append(
                        dict(
                            build=label,
                            route=name,
                            delta=offset,
                            heading=heading,
                            **result,
                        )
                    )
                    speeds.append(result["world_fps"])
                print(label, name, speeds, round(mean(speeds), 3), flush=True)
        bench93.grid.save("headings", rows)


if __name__ == "__main__":
    run()
