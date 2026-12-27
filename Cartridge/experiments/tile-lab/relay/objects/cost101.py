"""Measure the actor pass during actual play, including calls out of bank 241."""

from collections import Counter
import csv
from hashlib import sha256
import sys

from bench101 import BEFORE, OUT, PIN
from frame98 import CASES, ROUTES, camera, VIEW_SHARED, measure, collect

# Each probe starts an interval. Keep the entry and rejoin points
# in both binaries. Ignore an incomplete pass at either end of a run.
ACTOR = {
    0x6182: "weapon",
    0x5F3C: "list",
    0x64A2: "mask_finish",
    0x54B4: "next",
    0x54DD: "scan",
    0x56E4: "visibility",
    0x576B: "height",
    0x5A31: "picture",
    0x5A72: "bounds",
    0x5B5B: "floor",
    0x5C70: "mask",
    0x5CA2: "remember",
    0x5D17: "slots",
    0x5D44: "share",
    0x5ECB: "next",
    0x5ED1: "clear",
    0x5F5D: "list",
    0x6102: "list",
    0x47D3: "small",
    0x5D34: "slots",
    0x4E4D: "setup",
    0x4F96: "wall",
    0x4F99: "resident",
    0x50C2: "stage",
    0x5182: "pixels",
    0x520D: "metadata",
    0x5276: "fetch",
    0x52BC: "strips",
    0x53B2: "budget",
    0x53DD: "emit",
    0x53E0: "budget",
    0x5DC3: "slots",
    0x5E89: "slots",
}


def profile(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    totals = Counter()
    counts = Counter()
    trace = []
    try:
        gb = c.view(*pose, VIEW_SHARED)

        def stamp(tag):
            if tag == "weapon":
                assert not trace
            elif not trace:
                return
            if tag == "end":
                end = gb._cycles()
                for name, start in reversed(trace):
                    totals[name] += end - start
                    counts[name] += 1
                    end = start
                trace.clear()
            else:
                trace.append((tag, gb._cycles()))

        for pc, name in ACTOR.items():
            gb.hook_register(241, pc, stamp, name)
        for pc in (0x7762, 0x77E0):
            gb.hook_register(238, pc, stamp, "end")
        metrics = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert metrics == collect(rom, route, False)[1] and not metrics["overflow"]
    assert counts["weapon"] > 0 and counts["mask_finish"] == counts["weapon"]
    for name, ticks in sorted(totals.items()):
        yield dict(
            route=route,
            stage=name,
            draws=counts["weapon"],
            entries=counts[name],
            ticks=ticks,
            per_draw=round(ticks / counts["weapon"], 2),
        )
    yield dict(
        route=route,
        stage="total",
        draws=counts["weapon"],
        entries=counts["weapon"],
        ticks=sum(totals.values()),
        per_draw=round(sum(totals.values()) / counts["weapon"], 2),
    )


if __name__ == "__main__":
    rom = BEFORE.read_bytes()
    assert __debug__ and sha256(rom).hexdigest() == PIN
    runs = [("before", rom)]
    if "baseline" not in sys.argv:
        from bench101 import check_layout

        after = (OUT / "both.gbc").read_bytes()
        check_layout(after)
        runs.append(("after", after))
    OUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for label, data in runs:
        digest = sha256(data).hexdigest()
        for route in CASES:
            values = list(profile(data, route))
            print(label, route, values[-1]["per_draw"], flush=True)
            rows.extend(dict(build=label, **r, sha256=digest) for r in values)
    with (OUT / "actor-costs.csv").open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
