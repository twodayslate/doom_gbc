"""Compare v123 and v124 on matched PC views and free-running cartridge routes."""

import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from statistics import mean
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bench121
import bench122
import bench123
import build123
import numpy as np
import walk121
from bench121 import base
from bench122 import read
from build124 import OUT, PIN, TARGET, TRIALS
from columns102 import save
from PIL import Image, ImageDraw
from score import difference

ROMS = {"before": build123.TARGET, "after": TARGET}
ARCHIVES = {
    "cached": "4ef6587a24b9d934d057faebe18aa7003fb3909309469256c9fb9d5855fe4e27",
    "forced": "8663a85c96984f50ba57bfbfc1bab2705a2ec6a12c80443bfa403019ca670eb4",
    "doors": "e9e7ec4d12ddd048e766743c6692209cf51864c2bab734b61ded145831d47e70",
}
CSV_PIN = "a8b952da24d647c97be2a0b6af964b8c13027343088b1065fe376fa8c7ff2b8b"


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def reuse():
    """Only a byte-identical v123 archive can stand in for a fresh baseline."""
    src, dst = build123.OUT / "after", OUT / "before"
    files = sorted(src.glob("*.csv"))
    checksum = sha256()
    for file in files:
        checksum.update((file.name + "\n").encode())
        checksum.update(file.read_bytes())
    if checksum.hexdigest() != CSV_PIN:
        return False
    for key, pin in ARCHIVES.items():
        file = src / (key + ".npz")
        if not file.is_file() or digest(file) != pin:
            return False
    for task in ("scores", "time"):
        assert read(src, "builds-" + task) == [
            dict(build="after", size="8388608", sha256=PIN)
        ]
    dst.mkdir(parents=True, exist_ok=True)
    for key in ARCHIVES:
        name = key + ".npz"
        copyfile(src / name, dst / name)
    for file in files:
        save(
            dst / file.name, [dict(row, build="before") for row in read(src, file.stem)]
        )
    print("Reused verified v123 captures and timings", PIN, flush=True)
    return True


def sheet(title, names, pc, shots, filename, *, full=False, actors=False):
    """Draw identical-scale crops. Each hardware pixel occupies 2 × 2 pixels."""
    labels = (
        ("PC background" if full else "PC   /   4 × 4 average", base.PC, pc),
        ("Before   /   v123", base.BEFORE, shots["forced", "before"]),
        ("After   /   v124", base.AFTER, shots["forced", "after"]),
    )
    stride = 332 if actors else 268
    panel, write = base.page((1032, 216 + stride * len(names)), title)
    ratings = {
        row["build"]: float(row["six_route_fps"])
        for row in read(OUT, "summary")
        if row["test"] == "forced"
    }
    write(1012, 19, "Hangar   ·   Relay   ·   Matched cameras", base.MUTED, 20, "ra")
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
            else:
                count = (images[name] != shots["forced", "before"][name]).any(-1).sum()
                write(
                    x,
                    y,
                    "Baseline frame" if j == 1 else f"{count:,} pixels changed",
                    color,
                    18,
                )
            img = Image.fromarray(images[name])
            height = 288 if j and actors else 224
            if j:
                assert img.size == (160, height // 2)
            panel.paste(
                img.resize((320, height), Image.Resampling.NEAREST), (x, y + 31)
            )
    for j, (_, color, _) in enumerate(labels):
        x = 20 + 336 * j
        ImageDraw.Draw(panel).line(
            (x, panel.height - 108, x + 319, panel.height - 108), fill=color
        )
        if j == 0:
            write(x, panel.height - 98, "Six fallback routes    /    mean", color, 19)
        else:
            fps = ratings[("before", "after")[j - 1]]
            write(x, panel.height - 98, f"{fps:.2f} FPS", color, 20)
    if actors:
        footer = "The PC reference shows the background. The cartridge includes actors, weapon and HUD."
    else:
        source = "direct resize" if full else "4 × 4 average"
        footer = f"PC {source}. Close allows two RGB555 steps per channel. Exact requires all channels to match."
    write(20, panel.height - 64, footer, base.MUTED, 18)
    write(
        20,
        panel.height - 36,
        "The emulator skips the primary lookup for these images. Timed play keeps both caches enabled.",
        base.MUTED,
        18,
    )
    panel.save(OUT / filename)


def report():
    def sheets(frames, targets, views, cases, names, filename, full=False):
        pc = {s.name: s.pc for s in cases}
        title = "Rooms" if filename == "rooms.png" else "Doorways"
        sheet(title, names, pc if full else targets["pc4"], frames, filename, full=full)
        if filename == "rooms.png":
            sheet("Rooms", names, pc, frames, "rooms-native.png", full=True)
            landmarks = ("stairs-top", "toxic-walkway", "door-open", "computer")
            sheet(
                "Projection and tiles",
                landmarks,
                pc,
                frames,
                "highlights.png",
                full=True,
            )
            bench122.surface_scores(frames, targets, cases)
            bench123.consistency(frames, cases)
            bench123.gameplay(cases, pc)

    with patch.multiple(base, OUT=OUT, ROMS=ROMS, comparison=sheets):
        bench121.compare()
    save(OUT / "walk.csv", [r for tag in ROMS for r in read(OUT / tag, "walk")])
    bench123.coverage()
    bench122.budget()
    for name, fields in (
        ("matched-static", ("changed_pixels",)),
        ("hud", ("hud_changed", "playfield_changed")),
    ):
        records = read(OUT, name)
        assert len(records) == 246
        changed = [row for row in records if any(int(row[f]) for f in fields)]
        assert not changed, (name, len(changed), changed[:3])


def existing(folder, stamp):
    """Validate both parts before matching a final or baseline measurement."""
    return all(
        (folder / ("builds-" + task + ".csv")).is_file()
        and read(folder, "builds-" + task)
        == [dict(build=folder.name, size="8388608", sha256=stamp)]
        for task in ("scores", "time")
    ) and all(
        (folder / name).is_file()
        for name in (
            "forced.npz",
            "timing.csv",
            "continuous.csv",
            "walk.csv",
            "poses.csv",
        )
    )


def sample(path, stamp, cases, expected):
    """Capture only the forced secondary frames for an intermediate cartridge."""
    for key in ROMS:
        folder = OUT / key
        if existing(folder, stamp):
            rows = read(folder, "timing")
            with np.load(folder / "forced.npz") as archive:
                images = dict(archive)
            assert expected == [
                (r["view"], r["x"], r["y"], r["yaw"])
                for r in read(folder, "poses")
                if r["test"] == "forced"
            ]
            (continuous,) = read(folder, "continuous")
            return images, rows, continuous, read(folder, "walk")

    tag = "trial"
    with (
        TemporaryDirectory(dir=OUT) as tmp,
        patch.multiple(base, OUT=Path(tmp), ROMS={tag: path}),
        base.experiment(tag, "trial"),
    ):
        grid = base.grid
        images, poses, paths = grid.capture(tag, cases, "forced")
        assert all(events == dict(wide=0, grid=2, live=0) for events in paths.values())
        assert expected == [(s.name, *map(str, poses[s.name][:3])) for s in cases]
        grid.time()
        grid.boot()
        (continuous,) = read(grid.OUT, "continuous")
        rows = read(grid.OUT, "timing")
        walks = list(walk121.walk(path.read_bytes(), tag))
        return images, rows, continuous, walks


def variants(paths):
    """Benchmark the supplied images, then retain one summary per file."""
    if not existing(OUT / "before", PIN) and not reuse():
        bench122.capture("before", "full")
    cases = base.scenes()
    expected = [
        (r["view"], r["x"], r["y"], r["yaw"])
        for r in read(OUT / "before", "poses")
        if r["test"] == "forced"
    ]
    assert len(expected) == len(cases)
    with np.load(OUT / "before" / "forced.npz") as archive:
        baseline = dict(archive)
    references = {
        key: {s.name: base.pair(s.pc, baseline[s.name], mode)[0] for s in cases}
        for key, mode in (("pc4", "pc-4x4"), ("pc", "native"))
    }
    records, details, doors = [], [], []
    for path in [ROMS["before"], *paths]:
        stamp = digest(path)
        assert path.stat().st_size == 8388608
        actual, routes, continuous, walks = sample(path, stamp, cases, expected)
        assert digest(path) == stamp
        assert (
            len(routes) == 12
            and {r["route"] for r in routes} == base.grid.ROUTES.keys()
        )
        assert not any(int(r["live"]) or int(r["overflow"]) for r in routes)
        assert len(walks) == 8 and all(r["sha256"] == stamp for r in walks)
        changes = [
            int((actual[s.name] != baseline[s.name]).any(-1).sum()) for s in cases
        ]
        row = dict(
            variant=path.stem,
            sha256=stamp,
            views=len(cases),
            changed_views=sum(bool(n) for n in changes),
            changed_pixels=sum(changes),
        )
        for key, ref in references.items():
            info = base.grid.matched.scores(cases, ref, actual, path.stem)
            for metric in ("agreement", "exact", "boundary", "mae", "pass50"):
                row[key + "_" + metric] = info[metric]
        for subset, forced in (("primary", False), ("relay", True)):
            selected = [
                r for r in routes if (r["route"] in base.widths.ROUTES) == forced
            ]
            assert len(selected) == 6
            row[subset + "_fps"] = round(mean(float(r["fps"]) for r in selected), 5)
            row[subset + "_lcd_fps"] = round(
                mean(float(r["LCD_fps"]) for r in selected), 5
            )
        row.update(
            continuous_fps=continuous["fps"],
            min_route_fps=min(float(r["fps"]) for r in routes),
            min_walk_fps=min(float(r["fps"]) for r in walks),
        )
        assert not int(continuous["live"]) and int(continuous["refreshes"]) == 810
        print(row, flush=True)
        records.append(row)
        details.extend(dict(r, build=path.stem, sha256=stamp) for r in routes)
        doors.extend(dict(r, build=path.stem) for r in walks)
        save(OUT / "variant-walk.csv", doors)
        save(OUT / "variants.csv", records)
        save(OUT / "variant-routes.csv", details)
    if TARGET in paths:
        assert (
            next(r for r in records if r["sha256"] == digest(TARGET))["changed_pixels"]
            == 0
        )


def door_trials():
    """Isolate the extra clipping and installation changes at moving doors."""
    trials = {
        name: OUT / (name + ".gbc")
        for name in ("angles-bands-compose", "angles-bands-compose-clip")
    }
    records = []
    with patch.dict(bench121.ROMS, trials):
        for tag in ("before", *trials, "after"):
            if tag in trials:
                bench121.doors(tag)
            rom = bench121.ROMS[tag]
            pin = digest(rom)
            rows = read(OUT / tag, "approaches")
            assert len(rows) == 16 and all(r["sha256"] == pin for r in rows)
            records.extend(dict(row, build=rom.stem) for row in rows)
    save(OUT / "variant-approaches.csv", records)


def run(task, paths):
    assert __debug__ and digest(ROMS["before"]) == PIN
    OUT.mkdir(exist_ok=True, parents=True)
    with (
        patch.multiple(bench121, OUT=OUT, ROMS=ROMS),
        patch.multiple(bench122, OUT=OUT, ROMS=ROMS),
        patch.multiple(bench123, OUT=OUT, ROMS=ROMS, sheet=sheet),
    ):
        if task == "door-trials":
            return door_trials()
        if task == "variants":
            return variants(paths or [OUT / (label + ".gbc") for label in TRIALS])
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
            "variants",
            "door-trials",
        ),
    )
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    if args.paths and args.task != "variants":
        parser.error("Explicit ROM paths only apply to variants")
    run(args.task, args.paths)
