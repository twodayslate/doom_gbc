"""Measure nested simulation stages on completed game ticks only."""

from hashlib import sha256
from unittest.mock import patch
from columns102 import save
from pathlib import Path
import frame98 as f
from collections import Counter


hooks = {
    "sim": (238, 0x6CF5),
    "-sim": (238, 0x75BF),
    "walk": (238, 0x4FED),
    "-walk": (238, 0x7060),
    "trig": (238, 0x67F0),
    "-trig": (238, 0x7171),
    "floor": (238, 0x7324),
    "-floor": (238, 0x7189),
    "special": (242, 0x5B77),
    "-special": (238, 0x7199),
    "gun": (254, 0x7A6F),
    "-gun": (238, 0x71D6),
    "world": (242, 0x5D87),
    "-world": (238, 0x71E5),
    "ai": (247, 0x58AA),
    "-ai": (242, 0x5DD5),
    "missile": (242, 0x67F9),
    "-missile": (242, 0x5DFD),
    "mover": (248, 0x7B82),
    "-mover": (242, 0x5E0F),
    "flip": (244, 0x776B),
    "flip2": (244, 0x77E6),
}


def profile(route, rom):
    with patch.object(f, "HOOKS", hooks):
        trace, act = f.collect(rom, route)
        assert act == f.collect(rom, route, False)[1] and not act["overflow"]
    totals, calls = Counter(), Counter()
    active = []
    last = 0
    for tag, t, _ in trace:
        if tag == "sim":
            assert not active
            elapsed, count = Counter(), Counter()
        if active:
            elapsed[active[-1]] += t - last
        if tag.startswith("-"):
            if active:
                assert active.pop() == tag[1:]
                if tag == "-sim":
                    totals.update(elapsed)
                    calls.update(count)
        elif not tag.startswith("flip"):
            active.append(tag)
            count[tag] += 1
        last = t
    assert calls["sim"]
    return [
        dict(
            route=route,
            stage=name,
            tics=calls["sim"],
            calls=n,
            cycles=totals[name],
            mean_call=round(totals[name] / n, 1),
            mean_tic=round(totals[name] / calls["sim"], 1),
            fps=act["world_fps"],
        )
        for name, n in calls.items()
    ]


def run(before, after):
    rows = []
    for name, path in (("before", before), ("after", after)):
        rom = path.read_bytes()
        digest = sha256(rom).hexdigest()
        for route in f.CASES[9:]:
            rows += [
                dict(build=name, **row, sha256=digest) for row in profile(route, rom)
            ]
    save(after.parent / "simulation.csv", rows)


if __name__ == "__main__":
    import argparse

    if not __debug__:
        raise RuntimeError("Enable assertions for the simulation profiler")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    run(args.before, args.after)
