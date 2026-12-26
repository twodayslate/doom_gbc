"""Benchmark two cartridges with the v92 PC, gameplay and replay protocols.

Use time, controls, scores and replay before summary. The optional motion
and video tasks replay measured segments at the native LCD refresh rate.
"""

from contextlib import contextmanager
import sys
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import bench91 as surface
import bench92 as edges
import compare_grid90 as grid
from compare_fast_views import font
from report90 import fmt

OUT = edges.OUT.parent / "posts"
BEFORE = edges.ROMS["both"]
ROMS = {"before": BEFORE, "after": OUT / "both.gbc"}
LABELS = {"before": "Before", "after": "After"}
SCENES = {
    "stairs-bottom": "Stairwell",
    "portals-008": "Raised platform",
    "computer": "Computer room",
    "toxic-walkway": "Green walkway",
}


@contextmanager
def settings():
    with (
        patch.object(edges, "ROMS", ROMS),
        patch.object(edges, "LABELS", LABELS),
        patch.object(edges, "OUT", OUT),
        patch.object(edges, "NAMES", SCENES),
        patch.object(edges, "chart", chart),
        patch.object(surface, "SLOTS", surface.SLOTS[:2]),
        patch.object(surface, "SIZE", (1032, 608)),
        patch.object(surface.film, "COLORS", surface.film.COLORS[:2]),
    ):
        yield


@contextmanager
def experiment():
    with settings(), edges.experiment():
        yield


def parity(test, frames):
    """Compare actual colors at each pose before any scoring or scaling."""
    # bench91 temporarily aliases the baseline to 'grid' inside the image suite.
    a, b = frames["grid"], frames["after"]
    assert a.keys() == b.keys()
    for view in a:
        if view in ("spawn", "oblique"):
            continue  # illustrations outside the measured camera set
        assert (
            a[view].shape
            == b[view].shape
            == (144 if test.endswith("-actors") else 112, 160, 3)
        )
        delta = np.any(a[view] != b[view], axis=2)
        yield dict(
            test=test,
            view=view,
            pixels=delta.size,
            changed_pixels=int(delta.sum()),
        )


def chart(path, tags, stats, frames, views):
    """Draw the two builds next to each reference at exact 2× LCD scale."""
    if path != "pc-before-after.png":
        return  # The full and compact sheets coincide for two builds.
    fixed = surface.read("pixel-parity")
    assert len(fixed) == 394
    same = sum(int(r["changed_pixels"]) == 0 for r in fixed)
    replay = surface.read("holdout")
    assert len(replay) == 1734
    maps = sum(int(r["after_changed_cells"]) == 0 for r in replay)
    metrics = [
        ("PC pixel match", "pc4_grid_pct", "%"),
        ("Stair climb", "stairs_fps", " FPS"),
        ("Computer fight", "combat_fps", " FPS"),
        ("Walkway", "walkway_fps", " FPS"),
        ("Six-route mean", "six_route_mean_fps", " FPS"),
        ("Continuous play", "continuous_fps", " FPS"),
    ]
    width = 1040
    top = 344
    foot = top + len(SCENES) * 276
    page = Image.new("RGB", (width, foot + 114), "#101720")
    draw = ImageDraw.Draw(page)
    ink, muted = "#edf3fa", "#b4c4d7"

    def label(x, y, text, size, color=ink, anchor="la"):
        draw.text((x, y), text, font=font(size), fill=color, anchor=anchor)

    label(24, 16, "Hangar  /  Height changes", 32)
    label(width - 24, 24, "123 matched views    •    160 × 112", 20, muted, "ra")
    for k in range(0, len(metrics), 2):
        y = 129 + k * 32
        draw.rectangle((24, y, width - 25, y + 31), fill="#192533")
    for j, (tag, title) in enumerate(
        {"pc": "PC reference   /   4 × 4", **LABELS}.items()
    ):
        x = 24 + j * 336
        color = edges.COLORS["both" if tag == "after" else tag]
        label(x, 78, title, 24, color)
        draw.rectangle((x, 115, x + 319, 117), fill=color)
        for k, (name, key, unit) in enumerate(metrics):
            y = 132 + k * 32
            if tag == "pc":
                label(x + 8, y, name, 20, muted)
            else:
                label(x, y, fmt(str(stats[tag][key])) + unit, 20)
        for k, (key, name) in enumerate(SCENES.items()):
            y = top + 276 * k
            title = name if tag == "pc" else fmt(views[tag, key]) + "% match"
            label(x, y, title, 20, color)
            image = Image.fromarray(frames[tag][key])
            page.paste(image.resize((320, 224), Image.Resampling.NEAREST), (x, y + 32))
    label(
        24,
        foot + 8,
        "Pixel match allows two RGB555 steps per channel. The PC test forces the secondary grid.",
        18,
        muted,
    )
    label(
        24,
        foot + 36,
        "FPS counts completed page flips in gameplay with both cache layers enabled.",
        18,
        muted,
    )
    label(
        24,
        foot + 66,
        f"Unchanged output    /    {same} of {len(fixed)} fixed views    •    {maps:,} of {len(replay):,} replay tile maps",
        18,
        edges.COLORS["both"],
    )
    page.save(OUT / path)
    assert same == len(fixed) and maps == len(replay), (same, maps)


def measure_images():
    rows = []
    original = grid.sheet

    def record(name, frames, *a, **kw):
        if name in ("forced", "cached", "rotated") or name.endswith("-actors"):
            rows.extend(parity(name, frames))
        original(name, frames, *a, **kw)

    with patch.object(grid, "sheet", record):
        edges.run(["scores"])
    assert len(rows) == 123 * 2 + 120 + 7 * 4
    with experiment():
        grid.save("pixel-parity", rows)
    changed = [r for r in rows if r["changed_pixels"]]
    print(f"{len(rows)} fixed views, {len(changed)} changed")
    assert not changed, changed[:3]


def run(args):
    with settings():
        for task in args or ["time", "controls", "scores", "replay", "summary"]:
            if task == "scores":
                measure_images()
            else:
                edges.run([task])


if __name__ == "__main__":
    run(sys.argv[1:])
