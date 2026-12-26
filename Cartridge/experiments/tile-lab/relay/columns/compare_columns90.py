"""Measure five versions of the secondary grid renderer using the grid protocol.

Run controls, time, scores and replay in any order or separate processes.
Each task writes its own ROM manifest. Only the 'forced' static test disables
the primary directory. No replay images or camera overrides enter the timings.
"""

from contextlib import contextmanager, ExitStack
from dataclasses import replace
from functools import partial
import depth
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import compare_grid90 as grid
from compare_grid90 import watch as grid_watch
import matched
from score import difference, pair, scores

OUT = grid.WIDE.parent / "columns"
ROMS = {
    "grid": grid.ROMS["grid"],
    **{f"w{n}": OUT / f"w{n}.gbc" for n in (20, 40, 80, 160)},
}
LABELS = {
    "grid": "Before / 20",
    "w20": "Optimized / 20",
    "w40": "40 columns",
    "w80": "80 columns",
    "w160": "160 columns",
}


def watch(gb, tag, emit, *, dense=True):
    # All five ROMs use the same grid commit address. Catch unexpected
    # fallbacks during timed runs as well as the pose-by-pose comparisons.
    def record(event):
        assert event != "live", (tag, "E1M1 cache miss")
        emit(event)

    grid_watch(gb, "grid", record, dense=dense)


@contextmanager
def experiment():
    if not __debug__:
        raise RuntimeError("Run measurements with Python assertions enabled")
    OUT.mkdir(parents=True, exist_ok=True)
    with (
        patch.object(grid, "ROMS", ROMS),
        patch.object(grid, "OUT", OUT),
        patch.object(grid, "watch", watch),
        patch.object(matched, "OUT", OUT),
    ):
        yield


def offsets(cases):
    """Same seven natural grid hits as the previous before/after comparison."""
    shifted = []
    for i, case in enumerate(cases[:7]):
        x, y, *rest = case.camera
        pos = (x, y - 4) if i == 1 else (x + 4, y)
        shifted.append(replace(case, camera=(*pos, *rest)))
    desktop, poses = matched.capture(grid.BASE, shifted, desktop=True, actors=True)
    frames, rows = {"desktop": desktop}, []
    for tag in ROMS:
        frames[tag], p, paths = grid.capture(tag, shifted, "offset", actors=True)
        assert p == poses
        for name, counts in paths.items():
            x, y, yaw = p[name][:3]
            rows.append(dict(build=tag, view=name, x=x, y=y, yaw=yaw, **counts))
    grid.save("offset-actors", rows)
    names = grid.labels(shifted)
    titles = {**LABELS, "desktop": "Desktop"}
    grid.sheet("offset-actors", frames, names, titles)
    grid.sheet("before-after", frames, [names[i] for i in (1, 3, 5, 6)], titles)


def compare():
    cases = [s for s in grid.shots()[0] if s.background]
    rotated = list(grid.shift(cases))
    assert (len(cases), len(rotated)) == (123, 120)
    offsets(cases)
    dummy = np.zeros((112, 160, 3), "u1")
    pc = {
        k: {s.name: pair(s.pc, dummy, v)[0] for s in cases}
        for k, v in [("pc4", "pc-4x4"), ("pc", "native")]
    }
    desktop, poses = matched.capture(grid.BASE, cases, desktop=True)
    summary, details = [], []
    for test, group in [("cached", cases), ("forced", cases), ("rotated", rotated)]:
        if test == "rotated":
            desktop, poses = matched.capture(grid.BASE, group, desktop=True)
        refs = {"desktop": desktop}
        if test != "rotated":
            refs.update(pc)
        frames, actors = refs.copy(), {}
        for tag in ROMS:
            actual, p, paths = grid.capture(tag, group, test)
            assert poses == p
            frames[tag] = actual
            actors[tag], ap, _ = grid.capture(tag, group[:7], test, actors=True)
            assert all(poses[n] == ap[n] for n in ap)
            if test == "cached":
                for images in (frames, actors):
                    for s in group:
                        if s.name in images[tag]:
                            assert np.array_equal(
                                images["grid"][s.name], images[tag][s.name]
                            ), (test, tag, s.name)
            for target, ref in refs.items():
                stats = matched.scores(group, ref, actual, tag)
                if test == "rotated":
                    stats["boundary"] = ""  # The PC masks only fit the original poses.
                summary.append(
                    dict(
                        test=test, target=target, **grid.total(paths.values()), **stats
                    )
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
        names = [
            row
            for row in grid.labels(cases, "   +4.2°" if test == "rotated" else "")
            if row[0] in actors["grid"]
        ]
        if test == "cached":
            cached = frames["grid"]
            headings = {k: title + " / hit" for k, title in LABELS.items()}
        else:
            headings = LABELS
        grid.sheet(test + "-actors", actors, names, headings)
        titles = {**headings, "desktop": "Desktop"}
        if test != "rotated":
            titles["pc4"] = "PC   /   4 × 4"
        grid.sheet(test, frames, names, titles)
        if test == "forced":
            grid.sheet(
                "same-camera",
                {**frames, "hit": cached},
                names,
                {**LABELS, "hit": "Primary / 160 hit", "pc4": "PC   /   4 × 4"},
            )
    grid.save("accuracy", summary)
    grid.save("views", details)


def summarize(rows):
    for group in ("all", "wide", "grid"):
        subset = [r for r in rows if group == "all" or r["path"] == group]
        n = len(subset)
        pixels = sum(r["samples"] for r in subset)
        hits = grid.counts([r["path"] for r in subset])
        assert sum(hits.values()) == n
        for tag in ROMS:
            yield dict(
                group=group,
                build=tag,
                draws=n,
                **hits,
                hit_pct=round(100 * (hits["wide"] + hits["grid"]) / n, 4),
                samples=pixels,
                match_pct=round(100 * sum(r[tag] for r in subset) / pixels, 4),
                exact_pct=round(
                    100 * sum(r[tag + "_exact"] for r in subset) / pixels, 4
                ),
                pass50=sum(r[tag] * 2 >= r["samples"] for r in subset),
                better=sum(r[tag] > r["grid"] for r in subset),
                worse=sum(r[tag] < r["grid"] for r in subset),
            )


def replay():
    """Cold replay on one immutable route. All builds must resolve the same path."""
    scenes = grid.camera_history(OUT)
    records = grid.load(grid.WIDE / "full")
    with (
        TemporaryDirectory(dir=OUT) as folder,
        patch.object(grid.studio, "D", Path(folder)),
    ):
        desktop = grid.LiveHangar(
            grid.BASE, grid.WAD, Path(str(grid.BASE) + ".debug/symbols.noi")
        )
    views = [grid.camera_key(s, desktop.sectors) for s in scenes]
    for i in range(0, len(views), 64):
        desktop.projector.prepare(views[i : i + 64], stabilize=False)
    titles = {**LABELS, "desktop": "Desktop"}
    pictures = {n: {} for n in titles}
    targets = [int((j + 0.5) * len(scenes) / 8) for j in range(8)]
    captions, rows = [], []
    # Compare the entire 40-lane foreground buffer, including split cells.
    with (
        ExitStack() as stack,
        patch.object(depth, "snapshot", partial(depth.snapshot, individual=True)),
    ):
        engines = {
            n: grid.Renderer("dense160", p, stack, False) for n, p in ROMS.items()
        }
        for engine in engines.values():
            engine.engine.c.gb.hook_register(
                *grid.GRID_HIT, engine.calls.append, "grid"
            )
        for i, (scene, key) in enumerate(zip(scenes, views, strict=True)):
            if i % 250 == 0:
                print("draw", i, flush=True)
            hit = grid.covered(scene, records)
            expected = ["hit"] if hit else ["miss", "grid"]
            frames = {}
            panel = np.zeros((14, 20), bool)
            for tag, engine in engines.items():
                engine.calls.clear()
                frame = frames[tag] = engine.engine.read(scene)
                assert engine.calls == expected, (tag, i, engine.calls, expected)
                if hit or tag == "w20":
                    assert frame == frames["grid"], ("cache hit", tag, i)
                # Exclude the union of switch cells on all five cartridges.
                t, a = grid.planes(frame)
                panel |= (a & 8 != 0) & (np.isin(t, grid.LEVER) | (a & 7 == 4))
            valid = (~panel).repeat(8, 0).repeat(8, 1)
            ref = engines["grid"].decoder.draw(desktop.projector.maps[key], 0)
            draw = targets and i >= targets[0] and not hit and not panel.any()
            if draw:
                targets.pop(0)
                captions.append((i, f"Draw {i}    /    grid"))
                pictures["desktop"][i] = ref
            x, y, yaw, sector, eye = key[0]
            row = dict(
                draw=i,
                x=x,
                y=y,
                yaw=yaw,
                sector=sector,
                eye=eye,
                path="wide" if engines["grid"].calls == ["hit"] else "grid",
                samples=int(valid.sum()),
            )
            before = frames["grid"]
            for tag, engine in engines.items():
                frame = frames[tag]
                output = engine.decode(frame, panel)
                delta = difference(ref, output)
                row[tag] = int(np.count_nonzero(valid & (delta <= 2)))
                row[tag + "_exact"] = int(np.count_nonzero(valid & (delta == 0)))
                if tag != "grid":
                    row[tag + "_same_depth_clip_material"] = int(before[0] == frame[0])
                    row[tag + "_same_light"] = int(before[3] == frame[3])
                    row[tag + "_changed_cells"] = int(
                        np.any(grid.planes(before) != grid.planes(frame), axis=0).sum()
                    )
                if draw:
                    pictures[tag][i] = output
            rows.append(row)
    assert len(rows) == 1734 and not targets
    assert sum(r["path"] == "wide" for r in rows) == 20
    assert sum(r["path"] == "grid" for r in rows) == 1714
    summary = list(summarize(rows))
    grid.save("holdout", rows)
    grid.save("holdout-summary", summary)
    grid.sheet("holdout", pictures, captions, titles)
    for row in summary:
        print(row, flush=True)


def run(args):
    tasks = {
        "controls": grid.boot,
        "time": grid.time,
        "scores": compare,
        "replay": replay,
    }
    with experiment():
        start = grid.signature()
        for task in args or tasks:
            tasks[task]()
            assert grid.signature() == start
            grid.save("builds-" + task, start)


if __name__ == "__main__":
    run(sys.argv[1:])
