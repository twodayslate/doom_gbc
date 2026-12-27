"""Replay nearby headings to test sensitivity to the starting camera."""

from statistics import mean
from unittest.mock import patch

from bench125 import OUT, ROMS, base, digest, read, save


def run():
    rows = []
    for name in ("combat-offset", "walkway-offset", "climb-offset"):
        timings = {}
        for tag, path in ROMS.items():
            data = path.read_bytes()
            reference = next(r for r in read(OUT / tag, "timing") if r["route"] == name)
            with (
                patch.multiple(base, OUT=OUT, ROMS=ROMS),
                base.experiment(tag, "headings"),
            ):
                grid = base.grid
                (x, y, yaw), keys, n = grid.ROUTES[name]
                for delta in (-4, -2, -1, 0, 1, 2, 4):
                    c = grid.camera(data)
                    heading = (yaw + delta) % 256
                    events = []
                    try:
                        gb = c.view(x, y, heading, grid.VIEW_SHARED)
                        grid.watch(gb, tag, events.append)
                        record = grid.measure(gb, keys, n)
                    finally:
                        c.gb.stop(save=False)
                    assert (
                        record["end_mode"] == 1
                        and not record["overflow"]
                        and record["frames"] == n
                    )
                    counts = grid.counts(events)
                    record["fps"] = record.pop("world_fps")
                    assert counts["grid"] and not counts["live"]
                    if delta == 0:
                        for k in ("fps", "LCD_fps", "longest_hold_ms"):
                            assert float(record[k]) == float(reference[k])
                    timings[tag, delta] = float(record["fps"])
                    rows.append(
                        dict(
                            build=tag,
                            route=name,
                            heading=heading,
                            offset=delta,
                            **counts,
                            **record,
                            sha256=digest(path),
                        )
                    )
        print(
            name,
            {tag: mean(v for (t, _), v in timings.items() if t == tag) for tag in ROMS},
            flush=True,
        )
    save(OUT / "headings.csv", rows)


if __name__ == "__main__":
    run()
