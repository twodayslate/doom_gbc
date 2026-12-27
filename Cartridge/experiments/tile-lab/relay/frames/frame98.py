"""Partition intervals between successive background flips in real gameplay."""

from collections import Counter
import csv
from hashlib import sha256
from statistics import mean

from compare_single import ROUTES
from measure90 import VIEW_SHARED, camera, measure
from bench98 import BEFORE, OUT, PIN

# Label entry and exit separately. A pending page may be presented from a
# simulation tick. Track nested intervals to avoid billing that time twice.
HOOKS = {
    "sim": (238, 0x6CF5),
    "-sim": (238, 0x75BF),
    "view": (238, 0x71E8),
    "-view": (238, 0x761C),
    "world": (234, 0x7971),
    "-world": (238, 0x774B),
    "hud": (244, 0x7C20),
    "-hud": (238, 0x7756),
    "-hud2": (238, 0x77D5),
    "objects": (241, 0x6182),
    "-objects": (238, 0x7762),
    "-objects2": (238, 0x77E0),
    "present": (244, 0x7654),
    "-present": (244, 0x77FB),
    "wait": (241, 0x7F41),
    "-wait": (241, 0x7F59),
    "flip": (244, 0x776B),
    "flip2": (244, 0x77E6),
    "commit": (244, 0x7E1E),
    "-commit": (244, 0x7ED7),
    "grid": (115, 0x4098),
    "-grid": (20, 0x41A3),
    "pack": (234, 0x41B5),
    "-pack": (234, 0x71F6),
    "relief": (236, 0x73EF),
    "-relief": (236, 0x73F2),
    "writer": (118, 0x4000),
    "-writer": (118, 0x4430),
}


def collect(rom, route, enabled=True):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    trace = []
    try:
        gb = c.view(*pose, VIEW_SHARED)

        def stamp(tag):
            trace.append((tag, gb._cycles(), gb.memory[0xFF44]))

        if enabled:
            for tag, where in HOOKS.items():
                gb.hook_register(*where, stamp, tag)
        actual = measure(gb, buttons, n)
        return trace, actual
    finally:
        c.gb.stop(save=False)


CASES = (
    "turn",
    "fire",
    "combat",
    "walk",
    "walkway",
    "climb",
    "offset",
    "curved",
    "reverse",
    "combat-offset",
    "walkway-offset",
    "climb-offset",
)


def partition(events):
    active = []
    result = []
    budget = Counter()
    prev = 0
    start = None
    for tag, t, ly in events:
        budget[active[-1] if active else "other"] += t - prev
        prev = t
        if tag.startswith("flip"):
            if start is not None:
                assert sum(budget.values()) == t - start
                budget["total"] = t - start
                result.append((budget, ly))
            budget = Counter()
            start = t
        elif tag.startswith("-"):
            if active:
                assert active.pop() == tag[1:].rstrip("2"), (tag, t, ly, active)
            else:
                assert start is None
        else:
            active.append(tag)
    return result


def profile(rom, route):
    events, actual = collect(rom, route)
    control = collect(rom, route, False)[1]
    assert actual == control and not actual["overflow"], (actual, control)
    frames = partition(events)
    assert len(frames) > 10
    row = dict(route=route, intervals=len(frames), fps=actual["world_fps"])
    for k in [t for t in HOOKS if not t.startswith(("-", "flip"))] + ["other", "total"]:
        row[k] = round(mean(b[k] for b, _ in frames), 1)
    row["wait_pct"] = round(row["wait"] * 100 / row["total"], 2)
    row["max_flip_ly"] = max(ly for _, ly in frames)
    row["outside_blank"] = sum(not 144 <= ly <= 153 for _, ly in frames)
    assert not row["outside_blank"]
    return row


def run():
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    rows = []
    for tag, file in (("before", BEFORE), ("after", OUT / "both.gbc")):
        rom = file.read_bytes()
        for route in CASES:
            row = dict(build=tag, **profile(rom, route), sha256=sha256(rom).hexdigest())
            print(row, flush=True)
            rows.append(row)
    with (OUT / "frames.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    run()
