"""Capture matched views, measure narrow high-contrast stripes and record real play."""

from pathlib import Path
import numpy as np
import report
from benchmarks import write_rows
from inspect_views import references, OUT, errors


def stripes(image):
    # Work above the weapon. Require a local extremum, not just a wall edge.
    luma = (np.asarray(image, dtype="i4")[:80] @ [77, 150, 29]) // 256
    diff = np.diff(luma, axis=1)
    total = 0
    for sign in (-1, 1):
        mask = (sign * diff[:, :-1] >= 12) & (sign * diff[:, 1:] <= -12)
        runs = np.diff(np.pad(mask.T.astype(int), ((0, 0), (1, 1))), axis=1)
        lengths = np.nonzero(runs == -1)[1] - np.nonzero(runs == 1)[1]
        total += int(lengths[lengths >= 12].sum())
    return total


def compare():
    names = ["Packed", "World", "Finish", "Soft", "Relief"]
    ref = references(Path("build/source-bsp/pc-reference"))
    frames = [report.stills(n) for n in names] + [ref]
    tags = list(frames[0])
    rows = []
    for name, images in zip(names, frames):
        sample = []
        for tag, image in images.items():
            error, tile = errors(ref[tag], image) if tag in ref else ("", "")
            values = [error, tile, stripes(image)]
            if tag in ref:
                sample.append(values)
            rows.append(
                dict(
                    build=name,
                    view=tag,
                    mae=error,
                    tile_mae=tile,
                    stripe_pixels=values[-1],
                )
            )
        print(
            name,
            "mean RGB and tile error",
            np.mean(sample, axis=0)[:2],
            "stripe pixels",
            int(np.sum(sample, axis=0)[2]),
            flush=True,
        )
    write_rows(OUT / "full-images.csv", rows)
    report.LABELS = [
        "Before   /   Packed",
        "Full grid, original art",
        "First finishes",
        "Slopes",
        "After   /   Relief",
    ]
    report.gallery(frames, [-1, 0, 4], tags[:8], "full-reference", 3)
    report.gallery(frames, [0, 1, 4], tags, "full-grid", 3)
    report.gallery(
        frames,
        [0, 4],
        ["E1M1", "stairs-bottom", "toxic-walkway", "computer"],
        "full-before-after",
        2,
    )
    report.gallery(frames, range(5), tags, "full-trials", 2)


if __name__ == "__main__":
    compare()
    report.movie(
        ["Packed", "World", "Relief"],
        ["Before", "Full grid", "Full grid + new art"],
        "full-grid.mp4",
        "full-times.csv",
    )
