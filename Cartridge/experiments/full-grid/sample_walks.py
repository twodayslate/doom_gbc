"""Additional straight walks, keeping actors live, including off-axis controls."""

from unittest.mock import patch
import csv
from benchmarks import write_rows, measure, headroom, rom
from project import OUT
from motion import track

WALKS = {
    f"sector-{s}": (x, y, 0, "up", 80)
    for s, x, y in [
        (5, 3032, 1448),
        (7, 2568, 440),
        (30, 168, 1400),
        (38, 1656, 1448),
        (67, 3496, 2472),
        (13, 2488, 1272),
        (39, 1736, 1240),
    ]
}


# Leave the blocked start in the table and include a second attempt.
# These cross the new strips or travel along a different line.
WALKS.update(
    {
        f"control-{s}": (x, y, yaw, "up", 80)
        for s, x, y, yaw in [
            (67, 3552, 2240, 0),
            (7, 2568, 352, 0),
            (5, 3072, 1464, 192),
            (30, 264, 1368, 192),
            (38, 1592, 1448, 192),
            (13, 2552, 1384, 192),
            (39, 1760, 1304, 0),
        ]
    }
)


def trial(name):
    data = rom(name)

    def init(tag, key):
        return headroom.init("fast", key, data)

    rows = []
    with patch.dict(measure.trials, WALKS), patch.object(measure, "init", init):
        for k in WALKS:
            row = measure.run((name, k, False))
            row.update(measure.run((name, k, True)))
            rows.append(row)
    return rows


if __name__ == "__main__":
    names = ("Packed", "World", "Relief")
    rows = [r for name in ("Packed", "Relief") for r in trial(name)]
    write_rows(OUT / "full-walks.csv", rows)
    write_rows(
        OUT / "full-motion.csv",
        [track(name, test) for name in names for test in ("attack", "replay")],
    )
    table = []
    for name in names:
        with (OUT / (name + ".csv")).open() as f:
            table.extend(csv.DictReader(f))
    write_rows(OUT / "full-times.csv", table)
