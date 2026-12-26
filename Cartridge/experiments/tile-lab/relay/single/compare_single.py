"""Measure cache hits, fallback and mixed play on identical inputs.

The 123 PC-matched poses intentionally hit. For the fallback comparison only,
blank the 256 directory heads in the emulator, leaving code and files intact.
Use unmodified cartridges for every timing and rotated-camera measurement.
"""

import csv
from dataclasses import replace
import io
import struct
import sys
from unittest.mock import patch

import numpy as np
from pyboy import PyBoy
import bench_relay
from benchmark_combat import REFRESH_HZ
from benchmark_engine import queue_state
from capture90 import shots
import compare_widths
import expand
from freeplay import ROUTE
import linker
import matched
from measure90 import VIEW_SHARED
from precompute import BASE, OUT as WIDE, load
from score import scores, pair
import timing

OUT = WIDE.parent / "single"
ROMS = {"dense160": WIDE / "dense160.gbc", "single": OUT / "single.gbc"}
LABELS = {"dense160": "Before", "single": "After"}
# Keep the old timings, plus three genuine cache misses near the same
# landmarks. Only moving the start position changes cache eligibility.
ROUTES = timing.ROUTES.copy()
for name in ("combat", "walkway", "climb"):
    (x, y, a), keys, n = ROUTES[name]
    pose = (x, y + 4, a) if name == "climb" else (x + 4, y, a)
    ROUTES[name + "-offset"] = (pose, keys, n)


def save(name, rows):
    with patch.object(bench_relay, "OUT", OUT):
        bench_relay.save(name, rows)


def signature():
    with patch.object(bench_relay, "ROMS", ROMS):
        return bench_relay.signature()


def capture(file, cases, test, *, actors=False):
    """Assert the dispatch path for each pose, independent of the output scores."""
    events = []

    class Probe(matched.Camera):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if test == "forced":
                start = expand.DIRECTORY
                self.gb.memory[expand.BANK, start : start + 512] = bytes(512)
            for loc, name in [
                (linker.HIT, "hit"),
                (linker.MISS, "miss"),
                (linker.BSP, "bsp"),
            ]:
                self.gb.hook_register(
                    *loc, lambda value: events[-1].append(value), name
                )

        def view(self, *args, **kwargs):
            events.append([])
            return super().view(*args, **kwargs)

    with patch.object(matched, "Camera", Probe):
        frames, poses = matched.capture(file, cases, actors=actors)
    traces = {}
    for name, seq in zip(frames, events, strict=True):
        if name in ("spawn", "oblique"):
            # matched.capture adds unrotated illustrations. These are not scored.
            continue
        kind = "hit" if test == "cached" else "miss"
        assert seq and seq == (
            ["hit"] if kind == "hit" else ["miss", "bsp"]
        ) * seq.count(kind), (file, name, test, seq)
        traces[name] = seq.count(kind)
    assert len(traces) == len(cases)
    return frames, poses, traces


def shift(cases):
    directory = {struct.unpack_from("<HHB", key) for key in load(WIDE / "full")}
    with (WIDE / "full/candidates.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if r["group"] == "audit"]
    for case, row in zip(cases, rows, strict=True):
        x, y, yaw = map(int, (row["x"], row["y"], row["yaw"]))
        assert yaw == case.camera[2] and (x, y, yaw) in directory
        angle = (yaw + 3) % 256
        if (x, y, angle) not in directory:
            yield replace(case, camera=(*case.camera[:2], angle, *case.camera[3:]))


def sheet(name, frames, labels, titles, scale=2):
    with (
        patch.object(compare_widths, "OUT", OUT),
        patch.dict(compare_widths.LABELS, titles),
    ):
        compare_widths.sheet(frames, list(titles), labels, name, scale)


def offsets(cases):
    # Four units from the cached inspection cameras. These correspond to the
    # three extra timing routes. PC images belong only to the original poses.
    shifted = []
    for i, s in enumerate(cases[:7]):
        x, y, *rest = s.camera
        pose = (x, y - 4) if i == 1 else (x + 4, y)
        shifted.append(replace(s, camera=(*pose, *rest)))
    actors = {}
    expected = None
    for tag, file in ROMS.items():
        actors[tag], poses, _ = capture(file, shifted, "offset", actors=True)
        if expected is not None:
            assert poses == expected
        expected = poses
    labels = [(s.name, matched.LANDMARKS[i + 1]) for i, s in enumerate(shifted)]
    headings = {
        "dense160": "Before / stock fallback",
        "single": "After / Relay fallback",
    }
    sheet("offset-actors", actors, labels, headings, 3)
    sheet("before-after", actors, [labels[i] for i in (1, 3, 5, 6)], headings, 3)


def compare():
    cases = [s for s in shots()[0] if s.background]
    rotated = list(shift(cases))
    assert (len(cases), len(rotated)) == (123, 120)
    offsets(cases)
    pc = {
        k: {s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), v)[0] for s in cases}
        for k, v in [("pc4", "pc-4x4"), ("pc", "native")]
    }
    desktop, poses = matched.capture(BASE, cases, desktop=True)
    summary, details = [], []
    for test, group in [("cached", cases), ("forced", cases), ("rotated", rotated)]:
        if test == "rotated":
            desktop, poses = matched.capture(BASE, group, desktop=True)
        refs = {"desktop": desktop}
        if test != "rotated":
            refs.update(pc)
        frames = refs.copy()
        actors = {}
        for tag, file in ROMS.items():
            actual, p, events = capture(file, group, test)
            assert poses == p
            frames[tag] = actual
            actors[tag], ap, _ = capture(file, group[:7], test, actors=True)
            assert all(poses[n] == ap[n] for n in ap)
            for target, ref in refs.items():
                stats = matched.scores(group, ref, actual, tag)
                if test == "rotated":
                    # The supplied PC boundary masks do not follow camera rotation.
                    stats["boundary"] = ""
                summary.append(
                    dict(test=test, target=target, draws=sum(events.values()), **stats)
                )
                print(summary[-1], flush=True)
                for case in group:
                    name = case.name
                    v = scores(ref[name], actual[name])
                    x, y, yaw = poses[name][:3]
                    details.append(
                        dict(
                            test=test,
                            build=tag,
                            target=target,
                            view=name,
                            x=x,
                            y=y,
                            yaw=yaw,
                            draws=events[name],
                            agreement=round(v["match_pct"], 4),
                            exact=round(v["exact555_pct"], 4),
                        )
                    )
        if test == "cached":
            for pictures in (frames, actors):
                for name, image in pictures["dense160"].items():
                    assert np.array_equal(image, pictures["single"][name]), (
                        "cached",
                        name,
                    )
        caption = {"cached": "cache hit", "rotated": "live", "forced": "forced miss"}[
            test
        ]
        labels = [
            (
                s.name,
                matched.LANDMARKS[i + 1] + ("   +4.2°" if test == "rotated" else ""),
            )
            for i, s in enumerate(cases[:7])
            if s.name in actors["dense160"]
        ]
        headings = {k: v + " / " + caption for k, v in LABELS.items()}
        sheet(test + "-actors", actors, labels, headings, 3)
        sheet(
            test,
            frames,
            labels,
            {
                **headings,
                "desktop": "Desktop",
                **({"pc4": "PC   /   4 × 4"} if test != "rotated" else {}),
            },
        )
        if test == "cached":
            cached = frames["single"]
        if test == "forced":
            sheet(
                "same-camera",
                {**frames, "hit": cached},
                labels,
                {**headings, "hit": "Both / cache hit", "pc4": "PC   /   4 × 4"},
            )
    save("accuracy", summary)
    save("views", details)


def time():
    rows = []
    with (
        patch.object(timing, "ROUTES", ROUTES),
        patch.object(timing, "path", ROMS.__getitem__),
    ):
        for name in ROMS:
            for row in timing.run(name):
                route = row["route"]
                if route.endswith("-offset"):
                    assert not row["wide"], row
                rows.append(row)
    save("timing", rows)


def controls(tag, record=False):
    """Collect controller-only dispatch counts and optional video at normal speed."""
    g = PyBoy(
        io.BytesIO(ROMS[tag].read_bytes()), window="null", sound_emulated=True, cgb=True
    )
    try:
        g.set_emulation_speed(0)
        g.tick(240, True)
        g.button("start", delay=9)
        g.tick(249, True)
        m = g.memory
        assert m[0xC1A4] == 1 and m[0xC2FF] == VIEW_SHARED
        events = []
        for loc, name in [(linker.HIT, "hit"), (linker.MISS, "miss")]:
            g.hook_register(*loc, events.append, name)
        held = set()
        for step, (keys, n) in enumerate(ROUTE, 1):
            for k in sorted(held - set(keys)):
                g.button_release(k)
            for k in sorted(set(keys) - held):
                g.button_press(k)
            held = set(keys)
            events.clear()
            frames = []
            page = m[0xFF40] & 8
            flips = 0
            for _ in range(n):
                g.tick(1, True)
                new = m[0xFF40] & 8
                flips += new != page
                page = new
                if record:
                    frames.append(g.screen.image.convert("RGB").copy())
            assert (
                m[0xC1A4] == 1
                and m[0xC2FF] == VIEW_SHARED
                and not queue_state(g)["overflow"]
            )
            yield (
                dict(
                    step=step,
                    flips=flips,
                    hits=events.count("hit"),
                    misses=events.count("miss"),
                ),
                frames,
            )
    finally:
        g.stop(save=False)


def boot():
    rows = []
    totals = []
    with patch.object(bench_relay, "ROMS", ROMS):
        for tag in ROMS:
            raw = [r for r, _ in bench_relay.controls(tag)]
            watched = [r for r, _ in controls(tag)]
            for r, counts in zip(raw, watched, strict=True):
                assert r["step"] == counts["step"] and r["flips"] == counts["flips"]
                rows.append({**r, **counts})
            n = sum(r["refreshes"] for r in raw)
            flips = sum(r["flips"] for r in raw)
            totals.append(
                dict(
                    build=tag,
                    refreshes=n,
                    flips=flips,
                    fps=round(flips * REFRESH_HZ / n, 3),
                    hits=sum(r["hits"] for r in watched),
                    misses=sum(r["misses"] for r in watched),
                )
            )
    print(totals, flush=True)
    save("controls", rows)
    save("continuous", totals)


def run(args):
    tasks = {"controls": boot, "time": time, "scores": compare}
    OUT.mkdir(exist_ok=True, parents=True)
    start = signature()
    for key in args or tasks:
        tasks[key]()
    assert signature() == start
    save("builds", start)


if __name__ == "__main__":
    run(sys.argv[1:])
