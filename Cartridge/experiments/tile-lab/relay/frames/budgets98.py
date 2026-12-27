"""Compare publication deadlines without overwriting the selected ROM."""

import argparse
import csv
from hashlib import sha256
from statistics import mean

from bench98 import BEFORE, OUT
from build98 import DEADLINE, EXTRA, link, schedule
from frame98 import CASES
from verifyqueue98 import check


def budget(rom, deadline, extra):
    data = schedule(rom, deadline, extra)
    rows = [check(data, route, True, deadline, extra) for route in CASES]
    fight = next(r for r in rows if r["route"] == "combat")
    return dict(
        deadline=deadline,
        extra=extra,
        primary_mean_fps=round(mean(r["fps"] for r in rows[:6]), 3),
        grid_mean_fps=round(mean(r["fps"] for r in rows[6:]), 3),
        worst_hold_ms=max(r["hold_ms"] for r in rows),
        primary_fight_fps=fight["fps"],
        primary_fight_first_ammo_ms=fight["first_ammo_ms"],
        primary_fight_hold_ms=fight["hold_ms"],
        extra_refreshes=sum(r["missed_blanks"] for r in rows),
        deferred_pages=sum(r["queued"] for r in rows),
        max_extra_refreshes=max(r["max_missed"] for r in rows),
        late_pages=sum(r["late_pages"] for r in rows),
        max_ticks=max(r["max_ticks"] for r in rows),
        sha256=sha256(data).hexdigest(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "pairs",
        nargs="*",
        metavar="DEADLINE/EXTRA",
        default=["112/72", "108/56", "96/40", "72/16", f"{DEADLINE}/{EXTRA}"],
    )
    args = parser.parse_args()
    rom = link(BEFORE.read_bytes(), pacing=False)
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "budgets.csv").open("w", newline="") as f:
        for i, pair in enumerate(args.pairs):
            first, second = map(int, pair.split("/"))
            row = budget(rom, first, second)
            if not i:
                writer = csv.DictWriter(f, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            print(row, flush=True)
