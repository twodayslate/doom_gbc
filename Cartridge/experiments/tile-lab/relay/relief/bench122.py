"""Measure the linked v122 cartridge on the same cameras and inputs as v121."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from statistics import mean
from unittest.mock import patch

import bench121
import numpy as np
import walk121
from bench121 import POSES, base
from columns102 import save
from PIL import Image, ImageDraw
from score import difference, surfaces

OLD = bench121.OUT
OUT = OLD.parent / "relief"
ROMS = {"before": bench121.ROMS["after"], "after": OUT / "relief.gbc"}
PIN = "68c44213e54693262566cf0b9e45adb9e6c1dbe2bc64d3c1ca7cc475cebd60d8"
ARCHIVES = {
    "cached": "6ebe0e8299159d0e5d416f0930f812467499b384b10f885813ff51bcb4dd2a4f",
    "forced": "39931f4cc0d45c6fe17c3bb8164f13bfb48cea145613f83befc3b342ff5d2aa2",
    "doors": "dccadc9f2b7bc90ffd5f22d6bc9b1e58eb2ab89dfa6ecc0d584b0318301adc16",
}


def read(folder, key):
    with (folder / (key + ".csv")).open() as f:
        return list(csv.DictReader(f))


def reuse():
    """Keep the original measurements intact, including their ROM signatures."""
    old = OLD / "after"
    folder = OUT / "before"
    results = Path(bench121.__file__).parent / "results"
    rows = {}
    try:
        for name, pin in ARCHIVES.items():
            if sha256((old / (name + ".npz")).read_bytes()).hexdigest() != pin:
                return False
        for task in ("time", "scores"):
            key = "builds-" + task
            rows[key] = read(old, key)
            if rows[key] != [dict(build="after", size="8388608", sha256=PIN)]:
                return False
        for key in (
            "timing",
            "continuous",
            "controls",
            "opening",
            "approaches",
            "lifts",
        ):
            rows[key] = read(old, key)
            if rows[key] != [r for r in read(results, key) if r["build"] == "after"]:
                return False
        rows["poses"] = read(old, "poses")
        rows["walk"] = [r for r in read(results, "walk") if r["build"] == "after"]
    except FileNotFoundError:
        return False
    folder.mkdir(exist_ok=True)
    for name in ARCHIVES:
        copyfile(old / (name + ".npz"), folder / (name + ".npz"))
    for key, records in rows.items():
        save(folder / (key + ".csv"), [dict(r, build="before") for r in records])
    print("Reused v121 LCD captures and timings", PIN, flush=True)
    return True


def capture(tag, task):
    folder = OUT / tag
    folder.mkdir(exist_ok=True)
    with patch.multiple(base, OUT=OUT, ROMS=ROMS):
        if task in ("full", "scores"):
            base.capture(tag)
        if task in ("full", "time"):
            with base.experiment(tag, "time"):
                base.grid.time()
                base.grid.boot()
        if task in ("full", "motion"):
            bench121.doors(tag)
        if task in ("full", "walk"):
            records = list(walk121.walk(ROMS[tag].read_bytes(), tag))
            save(folder / "walk.csv", records)
            print(tag, "walk", [r["fps"] for r in records], flush=True)


def surface_scores(frames, targets, cases):
    """Group errors by PC labels. Weight each surface by its visible pixel count."""
    masks = [dict(surfaces(s.labels)) for s in cases]
    rows = []
    for target, refs in targets.items():
        for (test, tag), images in frames.items():
            delta = np.stack([difference(refs[s.name], images[s.name]) for s in cases])
            for name in masks[0]:
                select = np.stack([m[name] for m in masks])
                sample = delta[select]
                if sample.size:
                    rows.append(
                        dict(
                            test=test,
                            target=target,
                            build=tag,
                            surface=name,
                            **base.stats(sample),
                        )
                    )
    save(OUT / "surfaces.csv", rows)


def gameplay(cases):
    """Compare the same views with all hardware sprites and the status bar enabled."""
    by_name = {s.name: s for s in cases}
    examples = [by_name[name] for name in base.SCENES]
    columns = [("PC background", base.PC, {s.name: s.pc for s in examples})]
    poses = {}
    for tag, color in zip(ROMS, (base.BEFORE, base.AFTER)):
        images, poses[tag] = base.grid.matched.capture(ROMS[tag], examples, actors=True)
        columns.append((f"Cartridge   /   {tag.title()}", color, images))
    assert poses["before"] == poses["after"]
    hud = []
    for scene in examples:
        a, b = (images[scene.name] for _, _, images in columns[1:])
        changed = np.any(a[112:] != b[112:], axis=-1).sum()
        hud.append(dict(view=scene.name, pixels=160 * 32, changed=changed))
        assert not changed, scene.name
    save(OUT / "hud.csv", hud)
    sheet, write = base.page(
        (1032, 151 + 332 * len(examples)), "Hangar    /    Gameplay"
    )
    write(
        1012, 19, "Matched cameras      ·      Primary renderer", base.MUTED, 20, "ra"
    )
    for j, (label, color, frames) in enumerate(columns):
        x = 20 + 336 * j
        write(x, 66, label, color, 22)
        ImageDraw.Draw(sheet).rectangle((x, 98, x + 319, 100), fill=color)
        for i, s in enumerate(examples):
            y = 111 + 332 * i
            if j == 0:
                write(x, y, base.SCENES[s.name])
            img = Image.fromarray(frames[s.name])
            if j:
                assert img.size == (160, 144)
            height = 288 if j else 224
            sheet.paste(
                img.resize((320, height), Image.Resampling.NEAREST), (x, y + 32)
            )
    write(
        20,
        sheet.height - 40,
        "Cartridge views include actors, weapon and HUD. Pixel scores use separate background captures.",
        base.MUTED,
        18,
    )
    sheet.save(OUT / "gameplay.png")


def highlights(frames, targets):
    """Show a broken boundary, two lighting examples and an oblique wall."""
    names = {
        "portals-080": "Courtyard opening",
        "stairs-top": "Upper landing",
        "portals-014": "Outdoor ledge",
        "portals-045": "Oblique view",
    }
    sheet, write = base.page(
        (1032, 156 + 268 * len(names)), "Hangar    /    Lighting and depth"
    )
    write(1012, 19, "Matched cameras     ·     160 × 112", base.MUTED, 20, "ra")
    ref = targets["pc4"]
    columns = [
        ("PC   /   4 × 4 average", base.PC, ref),
        ("GBC   /   Before", base.BEFORE, frames["cached", "before"]),
        ("GBC   /   After", base.AFTER, frames["cached", "after"]),
    ]
    for j, (title, color, shots) in enumerate(columns):
        x = 20 + 336 * j
        write(x, 66, title, color, 22)
        ImageDraw.Draw(sheet).rectangle((x, 98, x + 319, 100), fill=color)
        for i, (name, caption) in enumerate(names.items()):
            y = 110 + 268 * i
            if j:
                pct = 100 * (difference(ref[name], shots[name]) <= 2).mean()
                caption = f"{pct:.2f}% close"
            write(x, y, caption, color)
            img = Image.fromarray(shots[name])
            sheet.paste(img.resize((320, 224), Image.Resampling.NEAREST), (x, y + 31))
    write(
        20,
        sheet.height - 38,
        "Cached backgrounds only. Close means within two RGB555 steps per channel.",
        base.MUTED,
        18,
    )
    sheet.save(OUT / "highlights.png")


def report():
    page = base.page
    compare = base.comparison

    def title(size, text):
        return page(size, text.replace("Door rendering", "Surface detail"))

    def sheets(frames, targets, views, cases, names, filename, full=False):
        compare(frames, targets, views, cases, names, filename, full)
        if filename == "rooms.png":
            compare(frames, targets, views, cases, names, "rooms-native.png", True)
            surface_scores(frames, targets, cases)
            highlights(frames, targets)
            gameplay(cases)

    with patch.multiple(base, OUT=OUT, ROMS=ROMS, page=title, comparison=sheets):
        bench121.compare()
    save(OUT / "walk.csv", [r for tag in ROMS for r in read(OUT / tag, "walk")])
    budget()


def budget():
    """Check route means, actual LCD changes and all eight approaches per mode."""
    cases = {(str(k), str(i)) for k in POSES for i in (0, 1)}
    signatures = {
        tag: sha256(path.read_bytes()).hexdigest() for tag, path in ROMS.items()
    }
    assert signatures == {r["build"]: r["sha256"] for r in read(OUT, "builds")}
    metrics = []
    for file, mode, fields in (
        ("approaches", "actors", ("fps", "lcd_fps")),
        ("approaches", "isolated", ("fps", "lcd_fps")),
        ("walk", "walk", ("fps",)),
        ("timing", "routes", ("fps", "LCD_fps")),
        ("continuous", "continuous", ("fps",)),
    ):
        for tag, digest in signatures.items():
            sample = [
                r
                for r in read(OUT, file)
                if r["build"] == tag and r.get("mode", mode) == mode
            ]
            if file == "timing":
                assert len(sample) == 12 and all(
                    int(r["overflow"]) == 0 for r in sample
                )
            elif file == "continuous":
                assert len(sample) == 1 and int(sample[0]["refreshes"]) == 810
            else:
                assert (
                    len(sample) == 8
                    and {(r["sector"], r["side"]) for r in sample} == cases
                )
                assert all(r["sha256"] == digest for r in sample)
                if file == "walk":
                    assert all(int(r["advance"]) > 100 for r in sample)
            for key in fields:
                values = [float(r[key]) for r in sample]
                metrics.append(
                    dict(
                        build=tag,
                        mode=mode,
                        measure=key,
                        runs=len(values),
                        minimum=min(values),
                        mean=round(mean(values), 3),
                        maximum=max(values),
                        sha256=digest,
                    )
                )
    save(OUT / "budget.csv", metrics)
    failed = [r for r in metrics if r["build"] == "after" and r["minimum"] < 10]
    assert not failed, failed
    print("10 FPS budget passed", signatures["after"], flush=True)


def run(task):
    assert __debug__ and sha256(ROMS["before"].read_bytes()).hexdigest() == PIN
    OUT.mkdir(parents=True, exist_ok=True)
    with patch.multiple(bench121, OUT=OUT, ROMS=ROMS):
        if task in ("all", "before", "force-before") and (
            task == "force-before" or not reuse()
        ):
            capture("before", "full")
        if task in ("all", "after"):
            capture("after", "full")
        if task in ("scores", "time", "motion", "walk"):
            capture("after", task)
        if task in ("all", "report"):
            report()
        if task == "budget":
            budget()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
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
    run(cli.parse_args().task)
