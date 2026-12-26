"""Count real world pages, light changes and independent background matches."""

import csv
import hashlib
import math
import sys

import numpy as np

from capture90 import ROM, WAD, VIEW_SHARED, capture
from command_history import symbols_for
from lighting import check
from matrix import metrics
from measure90 import actor_checks, measure
from movie import record
from native_maps import OUT, LIVE
from test_episode_consistency import Camera, Mission, Wad, encounter
from trial import CONTROLS, PRIOR, route
from walkway import sweep


def rom(tag):
    return (LIVE.parent if tag in ("live", "expanded") else OUT) / (tag + ".gbc")


def save(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def motion(tag, path=rom):
    # Every refresh matters. A palette flash can happen without a page flip.
    for name, keys in CONTROLS + [
        ("climb", ["up"]),
        ("zigzag", ["right"]),
        ("curved", ["up", "right"]),
        ("reverse", ["down", "left"]),
        ("still", []),
    ]:
        n = 120 if name in ("early", "climb", "still") else 300
        images, fps = record(
            tag, "climb" if name == "stairs" else name, keys, n, rom=path(tag)
        )
        levels = np.asarray(images)[:, :80, :, :].mean(axis=(1, 2, 3))
        step = np.abs(np.diff(levels))
        if name != "still":
            bench, _ = route(path(tag).read_bytes(), name, keys, False)
            assert fps == bench["world_fps"] and not bench["overflow"]
        yield dict(
            build=tag,
            route=name,
            refreshes=n,
            fps=fps,
            jumps15=int((step >= 15).sum()),
            largest=round(float(step.max()), 3),
            total_change=round(float(step.sum()), 3),
        )


def compare(tag):
    path = rom(tag)
    data = path.read_bytes()
    if tag == "fixed":
        assert (
            symbols_for(path)["_draw_shared_tiles"]
            == symbols_for(ROM)["_draw_shared_tiles"]
        )
    frames = np.asarray(capture(False, data)["lcd"])
    ref = np.load(PRIOR.with_name("reference.npz"))
    native = np.load(LIVE.with_suffix(".npz"))
    same = np.all(frames == native["lcd"], axis=(1, 2, 3)).sum()
    if tag in ("fixed", "moving", "steady"):
        np.testing.assert_array_equal(frames, native["lcd"])
        np.testing.assert_array_equal(actor_checks(data, False), native["actor"])
        lcd, hits = sweep(data, tag != "fixed")
        np.testing.assert_array_equal(
            lcd, np.load(LIVE.parent / "path-live.npz")["lcd"]
        )
        assert hits.sum() == (0 if tag == "fixed" else 21)
    return dict(
        build=tag,
        **metrics(frames, ref["pc"], ref["edges"]),
        same_as_live=same,
        sha256=hashlib.sha256(data).hexdigest(),
    )


def missions(tag, path=rom):
    data = path(tag).read_bytes()
    for n in range(1, 10):
        level = Mission(data, Wad(WAD), n)
        i, _, x, y, _ = encounter(level)
        tx, ty = level.actors[i][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        c = Camera(data, level, n, sound=True, readiness_refreshes=900)
        try:
            gb = c.view(x, y, yaw, VIEW_SHARED)
            row = measure(gb, ["right", "a"], 120)
            assert row["end_mode"] == 1 and row["frames"] == 120 and not row["overflow"]
            yield dict(build=tag, mission=n, **row)
        finally:
            c.gb.stop(save=False)


def combine(tags):
    for group in ("score", "motion", "missions", "light"):
        records = []
        for tag in tags:
            if group == "missions" and tag not in ("fixed", "moving"):
                continue
            if group == "light" and tag not in ("fixed", "moving", "steady", "live"):
                continue
            with (OUT / f"{tag}-{group}.csv").open() as file:
                records.extend(csv.DictReader(file))
        if records:
            save(group, records)


if __name__ == "__main__":
    for tag in sys.argv[1:]:
        if tag in ("fixed", "moving", "steady", "live"):
            results = check(rom(tag), pinned=tag != "fixed", before=tag == "live")
            print(results, flush=True)
            save(tag + "-light", [results])
        rates = list(motion(tag))
        save(tag + "-motion", rates)
        print(tag, [(r["route"], r["fps"], r["jumps15"]) for r in rates], flush=True)
        scores = compare(tag)
        print(scores, flush=True)
        save(tag + "-score", [scores])
        if tag in ("fixed", "moving"):
            save(tag + "-missions", list(missions(tag)))
    combine(sys.argv[1:])
