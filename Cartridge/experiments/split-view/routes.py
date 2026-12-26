"""Count distinct backgrounds. Repeat with hooks separately to measure path coverage."""

from inspect_views import rom
from project import OUT
import measure
import headroom
from unittest.mock import patch
import csv
import sys

EXTRA = {
    "stairs": (1205, 1232, 128, "right", 240),
    "climb": (1205, 1232, 128, "up", 82),
    "door": (2260, 496, 0, "right", 240),
    "computer": (2956, 392, 188, "right+a", 240),
    "crossing": (3824, 1278, 28, "right+a", 240),
    "ledge": (3824, 1278, 28, "up", 58),
}


def evaluate(name):
    data = rom(name)

    def init(t, key):
        return headroom.init("textured-play" if name == "v89" else "fast", key, data)

    with patch.dict(measure.trials, EXTRA), patch.object(measure, "init", init):
        with (OUT / (name + ".csv")).open("w") as s:
            for j, k in enumerate(measure.trials):
                if k in ("offset", "diagonal", "curve", "water"):
                    continue
                row = measure.run((name, k, False))
                if name not in ("v89", "v84"):
                    row.update(measure.run((name, k, True)))
                if not j:
                    w = csv.DictWriter(s, fieldnames=list(row))
                    w.writeheader()
                w.writerow(row)
                print(
                    name,
                    k,
                    row["background"],
                    row["hold_ms"],
                    row.get("hits", "-"),
                    row.get("draws", "-"),
                    flush=True,
                )


if __name__ == "__main__":
    for k in sys.argv[1:]:
        evaluate(k)
