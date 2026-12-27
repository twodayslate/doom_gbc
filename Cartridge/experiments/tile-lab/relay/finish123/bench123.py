"""Compare v123's Relay fallback with v122, isolating paired and forced hits."""

import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import bench121
import bench122
from build123 import PIN, TARGET, OUT
import numpy as np
from bench121 import base
from bench122 import read
from columns102 import save
from PIL import Image, ImageDraw
from score import difference

OLD = bench122.OUT
ROMS = {"before": bench122.ROMS["after"], "after": TARGET}
ARCHIVES = {
    "cached": "4ef6587a24b9d934d057faebe18aa7003fb3909309469256c9fb9d5855fe4e27",
    "forced": "fc85d28e7359c6921792a8da06e19a55c07799227a76b705c6a43661d1feeaf5",
    "doors": "cc7d05ca327c765118b961320eb2b0fdb01281d263acff5d14b1993dafdccd2c",
}


def reuse():
    """Reuse only the archived v122 captures and matching committed results."""
    src, dst = OLD / "after", OUT / "before"
    results = Path(bench122.__file__).parent / "results"
    rows = {}
    try:
        for file, pin in ARCHIVES.items():
            if sha256((src / (file + ".npz")).read_bytes()).hexdigest() != pin:
                return False
        for key in ("builds-time", "builds-scores"):
            rows[key] = read(src, key)
            if rows[key] != [dict(build="after", size="8388608", sha256=PIN)]:
                return False
        for key in (
            "timing",
            "continuous",
            "controls",
            "opening",
            "approaches",
            "lifts",
            "walk",
        ):
            rows[key] = read(src, key)
            if rows[key] != [r for r in read(results, key) if r["build"] == "after"]:
                return False
        rows["poses"] = read(src, "poses")
        expected = [
            r
            for r in read(results, "views")
            if r["build"] == "after" and r["target"] == "pc4"
        ]
        if rows["poses"] != [{k: r[k] for k in rows["poses"][0]} for r in expected]:
            return False
    except FileNotFoundError:
        return False
    dst.mkdir(exist_ok=True, parents=True)
    for file in ARCHIVES:
        copyfile(src / (file + ".npz"), dst / (file + ".npz"))
    for key, records in rows.items():
        save(dst / (key + ".csv"), [dict(r, build="before") for r in records])
    print("Reused v122 captures and timings", PIN, flush=True)
    return True


def sheet(title, names, pc, shots, filename, *, full=False, actors=False):
    """Every GBC panel is an unfiltered 2× LCD capture, including both forced runs."""
    labels = (
        ("PC background" if full else "PC   /   4 × 4 average", base.PC, pc),
        ("Relay   /   Before", base.BEFORE, shots["forced", "before"]),
        ("Relay   /   After", base.AFTER, shots["forced", "after"]),
        ("Primary   /   Both", "#b2c9fb", shots["cached", "after"]),
    )
    stride = 332 if actors else 268
    panel, write = base.page((1368, 180 + stride * len(names)), title)
    write(1348, 19, "Hangar    ·    Same camera and sector state", base.MUTED, 20, "ra")
    for j, (label, color, images) in enumerate(labels):
        x = 20 + 336 * j
        write(x, 66, label, color, 22)
        ImageDraw.Draw(panel).rectangle((x, 98, x + 319, 100), fill=color)
        for i, name in enumerate(names):
            y = 110 + stride * i
            if not j:
                write(x, y, base.SCENES.get(name, name))
            elif not actors:
                ref = (
                    base.pair(pc[name], images[name], "native")[0] if full else pc[name]
                )
                info = base.stats(difference(ref, images[name]))
                write(x, y, f"{info['agreement']:.2f}% close", color)
                write(x + 319, y, f"{info['exact']:.2f}% exact", base.MUTED, 19, "ra")
            img = Image.fromarray(images[name])
            height = 288 if j and actors else 224
            if j:
                assert img.size == (160, height // 2)
            panel.paste(
                img.resize((320, height), Image.Resampling.NEAREST), (x, y + 31)
            )
    if actors:
        note = "Actors, weapon and HUD enabled on the cartridge. The PC reference contains only the background."
    else:
        source = "a direct resize" if full else "a 4 × 4 average"
        note = f"PC scores use {source}. Close allows two RGB555 steps per channel. Exact requires all three channels to match."
    write(20, panel.height - 64, note, base.MUTED, 18)
    write(
        20,
        panel.height - 36,
        "Relay is forced by bypassing the primary directory in emulator memory. Both primary frames were checked pixel for pixel.",
        base.MUTED,
        18,
    )
    panel.save(OUT / filename)


def gameplay(cases, pc):
    """Check real framebuffers with actors enabled and trace both dispatch paths."""
    shots, rows, poses = {}, [], None
    with patch.object(base.grid, "watch", base.surface.columns.watch):
        for test in base.TESTS:
            for tag in ROMS:
                frames, actual, paths = base.grid.capture(tag, cases, test, actors=True)
                wide = test == "cached"
                assert all(
                    path == dict(wide=2 * wide, grid=2 * (not wide), live=0)
                    for path in paths.values()
                )
                if poses is None:
                    poses = actual
                assert poses == actual
                shots[test, tag] = frames
            for case in cases:
                a, b = (shots[test, tag][case.name] for tag in ROMS)
                changed = (a != b).any(-1)
                rows.append(
                    dict(
                        test=test,
                        view=case.name,
                        hud_pixels=160 * 32,
                        hud_changed=changed[112:].sum(),
                        playfield_changed=changed[:112].sum(),
                    )
                )
    save(OUT / "hud.csv", rows)
    assert not any(r["hud_changed"] for r in rows)
    assert not any(r["playfield_changed"] for r in rows if r["test"] == "cached")
    sheet(
        "Fallback    /    Gameplay",
        base.SCENES,
        pc,
        shots,
        "gameplay.png",
        full=True,
        actors=True,
    )


def coverage():
    """Measure the split between guarded camera hits, grid lookups and live traversal."""
    rows = []
    for filename in ("timing", "continuous"):
        for row in read(OUT, filename):
            wide, grid, live = (int(row[key]) for key in base.grid.PATHS)
            total = wide + grid + live
            assert total and not live
            rows.append(
                dict(
                    build=row["build"],
                    route=row.get("route", filename),
                    dispatches=total,
                    wide=wide,
                    grid=grid,
                    live=live,
                    primary_pct=round(100 * wide / total, 3),
                    grid_pct=round(100 * grid / total, 3),
                    combined_pct=round(100 * (wide + grid) / total, 3),
                )
            )
    save(OUT / "coverage.csv", rows)


def consistency(frames, cases):
    """Compare paths at identical fixed poses. This does not measure motion flicker."""
    rows = []
    for tag in ROMS:
        pairs = [
            (frames["cached", tag][s.name], frames["forced", tag][s.name])
            for s in cases
        ]
        primary, relay = map(np.stack, zip(*pairs, strict=True))
        delta = difference(primary, relay)
        error = np.abs(primary.astype("i2") - relay)
        for name, d, e in [
            (s.name, delta[i], error[i]) for i, s in enumerate(cases)
        ] + [("all", delta, error)]:
            rows.append(
                dict(
                    build=tag, view=name, **base.stats(d), mae=round(float(e.mean()), 4)
                )
            )
        print("Primary and Relay", rows[-1], flush=True)
    save(OUT / "consistency.csv", rows)


def report():
    def sheets(frames, targets, views, cases, names, filename, full=False):
        primary = frames["cached", "before"]
        assert len(primary) == 123 and all(
            np.array_equal(pic, frames["cached", "after"][key])
            for key, pic in primary.items()
        )
        pc = {s.name: s.pc for s in cases}
        title = "Fallback    /    " + (
            "Rooms" if filename == "rooms.png" else "Doorways"
        )
        sheet(title, names, pc if full else targets["pc4"], frames, filename, full=full)
        if filename == "rooms.png":
            sheet(title, names, pc, frames, "rooms-native.png", full=True)
            bench122.surface_scores(frames, targets, cases)
            consistency(frames, cases)
            scores = {
                (v["build"], v["view"]): v["agreement"]
                for v in views
                if v["target"] == "pc4" and v["test"] == "forced"
            }
            delta = {
                s.name: scores["after", s.name] - scores["before", s.name]
                for s in cases
            }
            order = sorted(delta, key=delta.get)
            sheet(
                "Relay    /    Two highest and two lowest changes",
                [order[-1], order[-2], order[1], order[0]],
                targets["pc4"],
                frames,
                "highlights.png",
            )
            sheet(
                "Fallback    /    Floors and lighting",
                ["portals-014", "toxic-walkway", "stairs-top", "portals-027"],
                targets["pc4"],
                frames,
                "floors.png",
            )
            gameplay(cases, pc)

    with patch.multiple(base, OUT=OUT, ROMS=ROMS, comparison=sheets):
        bench121.compare()
    save(OUT / "walk.csv", [r for tag in ROMS for r in read(OUT / tag, "walk")])
    coverage()
    bench122.budget()


def run(task):
    assert __debug__ and sha256(ROMS["before"].read_bytes()).hexdigest() == PIN
    OUT.mkdir(exist_ok=True, parents=True)
    with (
        patch.multiple(bench121, OUT=OUT, ROMS=ROMS),
        patch.multiple(bench122, OUT=OUT, ROMS=ROMS),
    ):
        if task in ("all", "before", "force-before") and (
            task == "force-before" or not reuse()
        ):
            bench122.capture("before", "full")
        if task in ("all", "after"):
            bench122.capture("after", "full")
        if task in ("scores", "time", "motion", "walk"):
            bench122.capture("after", task)
        if task in ("all", "report"):
            report()
        if task == "budget":
            bench122.budget()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=(
            "all",
            "before",
            "force-before",
            "after",
            "scores",
            "time",
            "motion",
            "walk",
            "report",
            "budget",
        ),
    )
    run(parser.parse_args().task)
