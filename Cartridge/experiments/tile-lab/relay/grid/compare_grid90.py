"""Measure the exact 160 cache, secondary grid cache and native fallback separately.

Suppress only the dense directory heads in the emulator for the 'forced'
PC comparison. All other tests and recordings use unmodified cartridges.
Static tests assert the whole dispatch sequence. Timing tests count decided
draws, because a cache probe may be pending at a refresh boundary.
"""

from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import bench_relay
from benchmark_combat import REFRESH_HZ
from benchmark_engine import queue_state
from capture90 import shots, LiveHangar, WAD
from compare_single import ROUTES, shift
import compare_widths
import expand
import freeplay
import linker
import matched
from measure90 import camera, measure, VIEW_SHARED
from moving import camera_key
from precompute import BASE, OUT as WIDE, load
from replay import camera_history
from replay_relay import Renderer, planes
from replay_wide import covered
from score import scores, pair, difference
from shared import LEVER
import studio

OUT = WIDE.parent / "grid"
ROMS = {"single": WIDE.parent / "single/single.gbc", "grid": OUT / "grid.gbc"}
GRID_HIT = (20, 0x4100)  # Committed secondary hit after the 160-column lookup misses.
PATHS = ("wide", "grid", "live")
ROUTE = freeplay.ROUTE


def save(name, rows):
    with patch.object(bench_relay, "OUT", OUT):
        bench_relay.save(name, rows)


def signature():
    with patch.object(bench_relay, "ROMS", ROMS):
        return bench_relay.signature()


def watch(gb, tag, emit, *, dense=True):
    if dense:
        gb.hook_register(*linker.HIT, emit, "wide")
        gb.hook_register(*linker.MISS, emit, "probe")
    gb.hook_register(*linker.BSP, emit, "live")
    if tag == "grid":
        gb.hook_register(*GRID_HIT, emit, "grid")


def counts(events):
    return {name: events.count(name) for name in PATHS}


def capture(tag, cases, test, *, actors=False):
    traces = []

    class Probe(matched.Camera):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if test == "forced":
                start = expand.DIRECTORY
                self.gb.memory[expand.BANK, start : start + 512] = bytes(512)
            watch(self.gb, tag, lambda name: traces[-1].append(name))

        def view(self, *args, **kwargs):
            traces.append([])
            return super().view(*args, **kwargs)

    with patch.object(matched, "Camera", Probe):
        frames, poses = matched.capture(ROMS[tag], cases, actors=actors)
    paths = {}
    for name, seq in zip(frames, traces, strict=True):
        if name in ("spawn", "oblique"):
            continue  # matched.capture adds two unscored illustrations.
        resolved = [v for v in seq if v != "probe"]
        assert resolved and len(set(resolved)) == 1, (tag, test, name, seq)
        kind = resolved[0]
        assert (test == "cached") == (kind == "wide"), (tag, test, name, seq)
        expected = ["wide"] if kind == "wide" else ["probe", kind]
        assert seq == expected * len(resolved), (tag, test, name, seq)
        paths[name] = counts(seq)
    assert len(paths) == len(cases)
    return frames, poses, paths


def sheet(name, frames, labels, titles, scale=2):
    with (
        patch.object(compare_widths, "OUT", OUT),
        patch.dict(compare_widths.LABELS, titles),
    ):
        compare_widths.sheet(frames, list(titles), labels, name, scale)


def labels(cases, suffix=""):
    return [
        (s.name, matched.LANDMARKS[i + 1] + suffix) for i, s in enumerate(cases[:7])
    ]


def offsets(cases):
    shifted = []
    for i, case in enumerate(cases[:7]):
        x, y, *rest = case.camera
        pos = (x, y - 4) if i == 1 else (x + 4, y)
        shifted.append(replace(case, camera=(*pos, *rest)))
    actors, rows = {}, []
    expected = None
    for tag in ROMS:
        actors[tag], poses, paths = capture(tag, shifted, "offset", actors=True)
        assert expected is None or expected == poses
        expected = poses
        for name, p in paths.items():
            x, y, yaw = poses[name][:3]
            rows.append(dict(build=tag, view=name, x=x, y=y, yaw=yaw, **p))
    save("offset-actors", rows)
    names = labels(shifted)
    titles = {"single": "Before / Relay", "grid": "After / Glide + Relay"}
    sheet("offset-actors", actors, names, titles, 3)
    sheet("before-after", actors, [names[i] for i in (1, 3, 5, 6)], titles, 3)


def total(rows, fields=PATHS):
    return {name: sum(row[name] for row in rows) for name in fields}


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
        frames, actors = refs.copy(), {}
        for tag in ROMS:
            actual, p, paths = capture(tag, group, test)
            assert poses == p
            frames[tag] = actual
            actors[tag], ap, _ = capture(tag, group[:7], test, actors=True)
            assert all(poses[n] == ap[n] for n in ap)
            for target, ref in refs.items():
                stats = matched.scores(group, ref, actual, tag)
                if test == "rotated":
                    stats["boundary"] = ""  # PC boundary masks are pose-specific.
                summary.append(
                    dict(test=test, target=target, **total(paths.values()), **stats)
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
                            **paths[name],
                            agreement=round(v["match_pct"], 4),
                            exact=round(v["exact555_pct"], 4),
                        )
                    )
        if test == "cached":
            for pictures in (frames, actors):
                for name, image in pictures["single"].items():
                    assert np.array_equal(image, pictures["grid"][name]), (
                        "cached",
                        name,
                    )
            cached = frames["single"]
        names = [
            row
            for row in labels(cases, "   +4.2°" if test == "rotated" else "")
            if row[0] in actors["single"]
        ]
        caption = {
            "cached": "160 hit",
            "rotated": "160 miss",
            "forced": "160 disabled",
        }[test]
        headings = {"single": "Before / " + caption, "grid": "After / " + caption}
        sheet(test + "-actors", actors, names, headings, 3)
        titles = {**headings, "desktop": "Desktop"}
        if test != "rotated":
            titles["pc4"] = "PC   /   4 × 4"
        sheet(test, frames, names, titles)
        if test == "forced":
            sheet(
                "same-camera",
                {**frames, "hit": cached},
                names,
                {**headings, "hit": "Both / 160 hit", "pc4": "PC   /   4 × 4"},
            )
    save("accuracy", summary)
    save("views", details)


def time():
    rows = []
    for tag, file in ROMS.items():
        data = file.read_bytes()
        for name, (pose, keys, n) in ROUTES.items():
            events = []
            original = None
            for watched in (False, True):
                c = camera(data)
                try:
                    g = c.view(*pose, VIEW_SHARED)
                    if watched:
                        watch(g, tag, events.append)
                    result = measure(g, keys, n)
                    assert (
                        result["end_mode"] == 1
                        and not result["overflow"]
                        and result["frames"] == n
                    )
                    if watched:
                        assert original == result and events, (
                            tag,
                            name,
                            original,
                            result,
                        )
                    else:
                        original = result
                finally:
                    c.gb.stop(save=False)
            resolved = [e for e in events if e != "probe"]
            assert (
                abs(events.count("probe") - events.count("live") - events.count("grid"))
                <= 1
            )
            if name.endswith("-offset"):
                assert "wide" not in resolved
            rows.append(
                dict(
                    build=tag,
                    route=name,
                    frames=original.pop("frames"),
                    fps=original.pop("world_fps"),
                    **counts(events),
                    changes=sum(x != y for x, y in zip(resolved, resolved[1:])),
                    **original,
                )
            )
            print(tag, name, rows[-1]["fps"], counts(events), flush=True)
    save("timing", rows)


def controls(tag, record=False):
    """One uninterrupted boot. The two extra hooks distinguish the secondary paths."""
    with ExitStack() as stack:
        with patch.object(freeplay, "path", ROMS.__getitem__):
            gb, events = freeplay.create(tag, stack)
        secondary = []
        watch(gb, tag, secondary.append, dense=False)
        # freeplay uses 'cached' and 'live' as the dense-hit and dense-miss labels.
        held = set()
        for step, (keys, n) in enumerate(ROUTE, 1):
            for key in sorted(held - set(keys)):
                gb.button_release(key)
            for key in sorted(set(keys) - held):
                gb.button_press(key)
            held = set(keys)
            events.clear()
            secondary.clear()
            frames = []
            m = gb.memory
            page = m[0xFF40] & 8
            flips = 0
            for _ in range(n):
                gb.tick(1, True)
                new = m[0xFF40] & 8
                flips += new != page
                page = new
                if record:
                    frames.append(gb.screen.image.convert("RGB").copy())
            assert (
                m[0xC1A4] == 1
                and m[0xC2FF] == VIEW_SHARED
                and not queue_state(gb)["overflow"]
            )
            assert abs(events.count("live") - len(secondary)) <= 1
            yield (
                dict(
                    step=step,
                    flips=flips,
                    wide=events.count("cached"),
                    grid=secondary.count("grid"),
                    live=secondary.count("live"),
                ),
                frames,
            )


def boot():
    rows, totals = [], []
    with patch.object(bench_relay, "ROMS", ROMS):
        for tag in ROMS:
            raw = [r for r, _ in bench_relay.controls(tag)]
            watched = [r for r, _ in controls(tag)]
            for r, observed in zip(raw, watched, strict=True):
                assert r["step"] == observed["step"] and r["flips"] == observed["flips"]
                rows.append({**r, **observed})
            stats = total(raw, ("refreshes", "flips"))
            fps = round(stats["flips"] * REFRESH_HZ / stats["refreshes"], 3)
            totals.append(dict(build=tag, **stats, fps=fps, **total(watched)))
    print(totals, flush=True)
    save("controls", rows)
    save("continuous", totals)


def summarize_replay(rows):
    for group in ("all", "wide", "non-wide", "grid", "live"):
        if group == "all":
            subset = rows
        elif group == "non-wide":
            subset = [r for r in rows if r["path"] != "wide"]
        else:
            subset = [r for r in rows if r["path"] == group]
        if not subset:
            continue
        # The group is selected by the hybrid's path. Both scores are
        # measured on exactly those draws. Report each build's own hits.
        n = len(subset)
        pixels = sum(r["samples"] for r in subset)
        for tag in ROMS:
            wide = sum(r["path"] == "wide" for r in subset)
            grid = sum(r["path"] == "grid" for r in subset) if tag == "grid" else 0
            yield dict(
                group=group,
                build=tag,
                draws=n,
                wide=wide,
                grid=grid,
                live=n - wide - grid,
                hit_pct=round(100 * (wide + grid) / n, 4),
                samples=pixels,
                match_pct=round(100 * sum(r[tag] for r in subset) / pixels, 4),
                exact_pct=round(
                    100 * sum(r[tag + "_exact"] for r in subset) / pixels, 4
                ),
                pass50=sum(r[tag] * 2 >= r["samples"] for r in subset),
                better=sum(r[tag] > r["single"] for r in subset),
                worse=sum(r[tag] < r["single"] for r in subset),
            )


def replay():
    """Historical E1M1 route with all floor and door changes. No timing here."""
    scenes = camera_history(OUT)
    records = load(WIDE / "full")
    with TemporaryDirectory(dir=OUT) as folder, patch.object(studio, "D", Path(folder)):
        desktop = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    views = [camera_key(s, desktop.sectors) for s in scenes]
    for i in range(0, len(views), 64):
        desktop.projector.prepare(views[i : i + 64], stabilize=False)
    titles = {
        "single": "Before / Relay",
        "grid": "After / Glide + Relay",
        "desktop": "Desktop",
    }
    pictures = {n: {} for n in titles}
    targets = [int((j + 0.5) * len(scenes) / 8) for j in range(8)]
    captions, rows = [], []
    with ExitStack() as stack:
        engines = {n: Renderer("dense160", p, stack, False) for n, p in ROMS.items()}
        hybrid = engines["grid"]
        hybrid.engine.c.gb.hook_register(*GRID_HIT, hybrid.calls.append, "grid")
        for i, (scene, key) in enumerate(zip(scenes, views, strict=True)):
            if i % 250 == 0:
                print("draw", i, flush=True)
            before = engines["single"].draw(scene)
            hit = covered(scene, records)
            assert engines["single"].calls == (["hit"] if hit else ["miss", "bsp"])
            hybrid.calls.clear()
            after = hybrid.engine.read(scene)
            if hit:
                assert hybrid.calls == ["hit"] and before == after, ("cache hit", i)
                path = "wide"
            else:
                assert hybrid.calls in (["miss", "bsp"], ["miss", "grid"]), (
                    i,
                    hybrid.calls,
                )
                path = "grid" if hybrid.calls[-1] == "grid" else "live"
            frames = {"single": before, "grid": after}
            # Exclude the union of dynamic switches before decoding both views.
            panel = np.zeros((14, 20), bool)
            for frame in frames.values():
                t, a = planes(frame)
                panel |= (a & 8 != 0) & (np.isin(t, LEVER) | (a & 7 == 4))
            valid = (~panel).repeat(8, 0).repeat(8, 1)
            ref = engines["single"].decoder.draw(desktop.projector.maps[key], 0)
            draw = targets and i >= targets[0] and not hit and not panel.any()
            if draw:
                targets.pop(0)
                captions.append((i, f"Draw {i}    /    {path}"))
                pictures["desktop"][i] = ref
            x, y, yaw, sector, eye = key[0]
            row = dict(
                draw=i,
                x=x,
                y=y,
                yaw=yaw,
                sector=sector,
                eye=eye,
                path=path,
                samples=int(valid.sum()),
                same_depth_clip_material=int(before[0] == after[0]),
                same_light=int(before[3] == after[3]),
                changed_cells=int(
                    np.any(planes(before) != planes(after), axis=0).sum()
                ),
            )
            for tag, engine in engines.items():
                output = engine.decode(frames[tag], panel)
                delta = difference(ref, output)
                row[tag] = int(np.count_nonzero(valid & (delta <= 2)))
                row[tag + "_exact"] = int(np.count_nonzero(valid & (delta == 0)))
                if draw:
                    pictures[tag][i] = output
            rows.append(row)
    assert len(rows) == 1734 and not targets
    assert sum(r["path"] == "wide" for r in rows) == 20
    assert sum(r["path"] == "grid" for r in rows) == 1714, (
        "Incomplete first-level coverage"
    )
    summary = list(summarize_replay(rows))
    save("holdout", rows)
    save("holdout-summary", summary)
    sheet("holdout", pictures, captions, titles)
    for row in summary:
        print(row, flush=True)


def run(args):
    if not __debug__:
        raise RuntimeError("Run measurements with Python assertions enabled")
    tasks = {"controls": boot, "time": time, "scores": compare, "replay": replay}
    OUT.mkdir(exist_ok=True, parents=True)
    start = signature()
    for key in args or tasks:
        tasks[key]()
    assert signature() == start
    save("builds", start)


if __name__ == "__main__":
    run(sys.argv[1:])
