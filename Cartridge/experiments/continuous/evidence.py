"""Matched GBC stills and side-by-side, one-video-frame-per-refresh play."""

from pathlib import Path
from unittest.mock import patch
import csv
import numpy as np
import report
from benchmarks import write_rows, measure
from project import OUT
from compare_grid import stripes
from inspect_views import references, errors
from sample_walks import WALKS
from motion import track

NAMES = ["Relief", "Center272", "EdgesOnly", "Glide"]
TESTS = [
    ("control-7", "Computer room", "Walk"),
    ("control-38", "Pillars", "Walk"),
    ("control-30", "Far wall", "Walk"),
    ("sector-5", "Side passage", "Walk"),
    ("climb", "Staircase", "Climb"),
    ("stairs", "Landing", "Turn"),
    ("attack", "Two enemies", "Walk and fire"),
    ("open", "Doorway", "Open and enter"),
    ("computer", "Computer room", "Turn and fire"),
    ("ledge", "Elevated enemy", "Approach"),
    ("crossing", "Zigzag path", "Turn and fire"),
]


def rows(file):
    with (OUT / file).open() as f:
        return list(csv.DictReader(f))


def compare():
    ref = references(Path("build/source-bsp/pc-reference"))
    frames = [report.stills(name) for name in NAMES] + [ref]
    report.LABELS = [
        "Before   /   Relief",
        "Camera only",
        "Edges only",
        "After   /   Glide",
    ]
    tags = list(frames[0])
    report.gallery(
        frames,
        [0, 3],
        ["stairs-bottom", "stairs-top", "toxic-walkway", "door-closed"],
        "continuous-pairs",
        2,
    )
    report.gallery(frames, [0, 3], tags, "continuous-all", 3)
    report.gallery(frames, [-1, 0, 3], tags[:8], "continuous-reference", 3)
    values = []
    for n, frame in zip(NAMES, frames):
        sample = []
        for tag, image in frame.items():
            mae, tile = errors(ref[tag], image) if tag in ref else ("", "")
            count = stripes(image)
            if tag in ref:
                sample.append([mae, tile, count])
            values.append(
                dict(name=n, view=tag, mae=mae, tile_mae=tile, stripe_pixels=count)
            )
        print(
            n, np.mean(sample, axis=0)[:2], int(np.sum(sample, axis=0)[2]), flush=True
        )
    write_rows(OUT / "continuous-images.csv", values)


def movie():
    timings = [r for name in NAMES for r in rows(name + ".csv")]
    assert len(timings) == 52
    write_rows(OUT / "continuous-times.csv", timings)
    base = [
        dict(tag=r["tag"], test=r["test"], background=r["background"]) for r in timings
    ]
    for r in rows("continuous-all-changes.csv"):
        if r["test"] in WALKS:
            base.append(dict(tag=r["name"], test=r["test"], background=r["scene_fps"]))
    write_rows(OUT / "continuous-rates.csv", base)
    with patch.dict(measure.trials, WALKS):
        report.movie(
            ["Relief", "Glide"],
            ["Before   /   Relief", "After   /   Glide"],
            "continuous.mp4",
            "continuous-rates.csv",
            runs=TESTS,
        )
    write_rows(
        OUT / "continuous-motion.csv",
        [track(n, test) for n in NAMES for test in ("attack", "replay")],
    )


if __name__ == "__main__":
    compare()
    movie()
