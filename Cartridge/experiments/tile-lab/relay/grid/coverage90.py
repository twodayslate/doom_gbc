"""Plot measured cache use on the same independent camera replay."""

import csv
from hashlib import sha256
from PIL import Image, ImageDraw
import numpy as np
from build_grid90 import ROOT, TARGET
from compare_fast_views import font
from fans90 import level


def plot():
    with (ROOT / "holdout.csv").open() as f:
        poses = list(csv.DictReader(f))
    with (ROOT / "cells.csv").open() as f:
        checks = {r["group"]: r for r in csv.DictReader(f)}
    with (ROOT / "builds.csv").open() as f:
        hashes = {r["build"]: r["sha256"] for r in csv.DictReader(f)}
    assert (
        hashes["grid"]
        == checks["map"]["sha256"]
        == sha256(TARGET.read_bytes()).hexdigest()
    )
    assert int(checks["map"]["live_exits"]) == 0
    count = len(poses)
    assert count == 1734
    arr = level().grid
    bg = "#0e141c"
    cream = "#ecf4ff"
    pale = "#afc0d4"
    gold = "#ffbc72"
    green = "#65dbc2"
    out = Image.new("RGB", (1320, 640), bg)
    draw = ImageDraw.Draw(out)

    def label(x, y, title, size, color=cream):
        draw.text((x, y), title, fill=color, font=font(size))

    label(34, 22, "Hangar    /    Cache use along the first-level replay", 30)
    for i, name in enumerate(("Before    /    Relay", "After    /    Glide + Relay")):
        x = 34 + 656 * i
        seen = []
        for p in poses:
            u, v = int(p["x"]) // 16, int(p["y"]) // 16
            hit = p["path"] == "wide" or (i and p["path"] == "grid")
            seen.append((x + 2 * u, 176 + 2 * v, hit))
        n = sum(v[2] for v in seen)
        label(x, 83, name, 22)
        label(
            x,
            119,
            f"{n:,} of {count:,} draws cached   ·   {100 * n / count:.2f}%",
            23,
            green,
        )
        for v, u in np.argwhere(arr != 255):
            a, b = x + 2 * int(u), 176 + 2 * int(v)
            draw.rectangle((a, b, a + 1, b + 1), fill="#34465d")
        for u, v, hit in sorted(seen, key=lambda q: q[2]):
            draw.ellipse((u - 2, v - 2, u + 2, v + 2), fill=green if hit else gold)
    for x, c, title in [
        (34, green, "Cache hit"),
        (210, gold, "Live geometry search"),
        (502, "#34465d", "Mapped area"),
    ]:
        draw.rectangle((x, 554, x + 18, 572), fill=c)
        label(x + 29, 552, title, 18, pale)
    label(
        34,
        595,
        "After   ·   20 exact views and 1,714 cached geometry paths. Separate CPU checks covered all 17,312 cells.",
        20,
    )
    out.save(ROOT / "coverage.png")


if __name__ == "__main__":
    plot()
