"""Build a same-camera sheet and cross-check results against the tested ROMs."""

import csv
from decimal import Decimal, ROUND_HALF_UP
import numpy as np
from PIL import Image, ImageDraw
from compare_fast_views import font
import compare_grid90 as grid
from compare_columns90 import OUT, ROMS, experiment
from score import pair, scores


def read(name):
    with (OUT / (name + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def fmt(s):
    return str(Decimal(s).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def summary():
    manifest = grid.signature()
    for part in ("time", "controls", "scores", "replay"):
        assert manifest == [
            dict(r, size=int(r["size"])) for r in read("builds-" + part)
        ]
    grid.save("builds", manifest)
    rows = []
    for tag in ROMS:

        def match(data, **fields):
            return [
                r
                for r in read(data)
                if r["build"] == tag and fields.items() <= r.items()
            ]

        (control,) = match("continuous")
        (holdout,) = match("holdout-summary", group="all")
        (pc,) = match("accuracy", target="pc4", test="forced")
        (primary,) = match("accuracy", target="pc4", test="cached")
        timings = {r["route"]: r["fps"] for r in match("timing")}
        assert (
            len(timings) == 12 and holdout["live"] == "0" and holdout["draws"] == "1734"
        )
        (comp,) = [
            r
            for r in read("components")
            if r["trial"] == ("before" if tag == "grid" else tag)
        ]
        assert all(comp[k] == v for k, v in timings.items() if k in comp)
        rows.append(
            dict(
                build=tag,
                coverage_pct=holdout["hit_pct"],
                continuous_fps=control["fps"],
                six_route_mean_fps=comp["mean_fps"],
                combat_fps=timings["combat-offset"],
                walkway_fps=timings["walkway-offset"],
                stairs_fps=timings["climb-offset"],
                pc4_grid_pct=pc["agreement"],
                pc4_grid_exact_pct=pc["exact"],
                pc4_primary_pct=primary["agreement"],
                desktop_replay_pct=holdout["match_pct"],
            )
        )
    grid.save("summary", rows)
    return {r["build"]: r for r in rows}


def sheet(stats):
    # Re-capture the original buffers instead of extracting parts of a sheet.
    examples = [s for s in grid.shots()[0] if s.background][:7]
    names = {
        "entrance": "Entrance",
        "stairs-bottom": "Stairs",
        "toxic-walkway": "Walkway",
        "door-open": "Open door",
        "computer": "Computer room",
    }
    cases = [s for s in examples if s.name in names]
    assert len(cases) == 5
    cols = ["pc", "w20", "w40", "w80", "w160"]
    titles = [
        "PC  /  4 × 4",
        "20  /  before + after",
        "40 columns",
        "80 columns",
        "160 columns",
    ]
    colors = ["#9dcaff", "#93ebc9", "#dfc399", "#c2b8ff", "#feb6bf"]
    ref = {
        s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases
    }
    frames = {"pc": ref}
    for tag in ROMS:
        frames[tag], _, _ = grid.capture(tag, cases, "forced")
    views = {
        (r["build"], r["view"]): r["agreement"]
        for r in read("views")
        if r["test"] == "forced" and r["target"] == "pc4"
    }
    page = Image.new("RGB", (1712, 1660), "#0d141c")
    d = ImageDraw.Draw(page)

    def label(x, y, t, size, color="#e9f0fa", anchor="la"):
        d.text((x, y), t, font=font(size), fill=color, anchor=anchor)

    label(24, 16, "Hangar    /    Cached geometry", 34)
    label(
        1688,
        24,
        "Five matched cameras     •     160 × 112 backgrounds",
        22,
        "#a4bacc",
        "ra",
    )
    for j, (tag, title, color) in enumerate(zip(cols, titles, colors, strict=True)):
        x = 24 + 336 * j
        label(x, 81, title, 25, color)
        d.rectangle((x, 121, x + 319, 123), fill=color)
        if j == 0:
            label(x, 137, "Six-route mean FPS", 20)
            label(x, 172, "123-view PC match", 20)
        else:
            for y, k, unit in [
                (137, "six_route_mean_fps", ""),
                (172, "pc4_grid_pct", "%"),
            ]:
                val = fmt(stats[tag][k]) + unit
                if tag == "w20":
                    val = fmt(stats["grid"][k]) + unit + "   →   " + val
                label(x, y, val, 22)
        for i, s in enumerate(cases):
            y = 229 + 279 * i
            if j == 0:
                label(x, y, names[s.name], 20, color)
            else:
                value = scores(ref[s.name], frames[tag][s.name])["match_pct"]
                assert abs(float(views[tag, s.name]) - value) < 0.0001
                label(x, y, fmt(views[tag, s.name]) + "%", 20, color)
            if tag == "w20":
                np.testing.assert_array_equal(
                    frames[tag][s.name], frames["grid"][s.name]
                )
            page.paste(
                Image.fromarray(frames[tag][s.name]).resize(
                    (320, 224), Image.Resampling.NEAREST
                ),
                (x, y + 31),
            )
    label(
        24,
        1621,
        "Exact-view cache bypassed for pixel tests only.   Match allows ±2 per RGB555 channel.   FPS measured separately in gameplay.",
        19,
        "#b7c8db",
    )
    page.save(OUT / "comparison.png")


if __name__ == "__main__":
    with experiment():
        sheet(summary())
