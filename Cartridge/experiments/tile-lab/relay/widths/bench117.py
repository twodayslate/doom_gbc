"""Measure v116 and the wider native grids on the same cameras and routes.

Run scores, time and controls in any order, then report and video. Pass
--extra NAME to each command to include OUT/NAME.gbc in the comparison.
"""

import argparse
import re
from statistics import mean
from unittest.mock import patch

import bench91 as surface
import compare_grid90 as grid
import film_columns90 as film
import numpy as np
import views116
from build117 import BEFORE, OUT
from compare_fast_views import font
from PIL import Image, ImageDraw
from report90 import fmt
from score import pair, scores

TITLE = "Hangar   /   Projection width"
LABELS = {
    "before": "Before  ·  20 columns",
    "w40": "40 columns",
    "w80": "80 columns",
    "w160": "160 columns",
    "split40": "40 · early merge",
}
COLORS = ("#ffbf80", "#8ce6c8", "#bbabfc", "#80cbff", "#f5a7bc", "#f8dd88")
ROUTES = (
    "offset",
    "curved",
    "reverse",
    "combat-offset",
    "walkway-offset",
    "climb-offset",
)


def measure_images():
    # Capture the actual LCD so both banks of resident tiles, hardware flips
    # and sector lighting are evaluated by the emulator. v91's wrapper uses
    # "grid" internally for the baseline image and restores "before" on disk.
    original = grid.sheet
    names = [s.name for s in grid.shots()[0] if s.background]
    assert len(names) == 123

    def images(name, frames, labels, titles, scale=2):
        if name == "cached":
            for tag in grid.ROMS:
                for key in names:
                    assert np.array_equal(frames[tag][key], frames["grid"][key]), (
                        tag,
                        key,
                    )
        if name in ("offset-actors", "forced-actors", "cached", "rotated-actors"):
            original(name, frames, labels, titles, scale)

    with patch.object(grid, "sheet", images):
        surface.images(views116.compare)


def summarize():
    builds = grid.signature()
    read = surface.read
    for task in ("scores", "time", "controls"):
        assert builds == [
            dict(r, size=int(r["size"])) for r in read("builds-" + task)
        ], f"Run {task} on this set of ROMs"
    grid.save("builds", builds)
    result = {}
    for tag in grid.ROMS:

        def get(file, **keys):
            (row,) = [
                r for r in read(file) if r["build"] == tag and keys.items() <= r.items()
            ]
            return row

        paths = {r["route"]: r for r in read("timing") if r["build"] == tag}
        speed = {k: float(r["fps"]) for k, r in paths.items()}
        assert paths.keys() == grid.ROUTES.keys() and len(paths) == 12
        forced = get("accuracy", test="forced", target="pc4")
        cached = get("accuracy", test="cached", target="pc4")
        assert forced["views"] == cached["views"] == "123"
        assert forced["grid"] == cached["wide"] == "246"
        result[tag] = dict(
            build=tag,
            continuous_fps=get("continuous")["fps"],
            primary_mean_fps=round(
                mean(v for k, v in speed.items() if k not in ROUTES), 5
            ),
            six_route_mean_fps=round(mean(speed[k] for k in ROUTES), 5),
            combat_fps=speed["combat-offset"],
            walkway_fps=speed["walkway-offset"],
            stairs_fps=speed["climb-offset"],
            longest_hold_ms=max(int(paths[k]["longest_hold_ms"]) for k in ROUTES),
            pc4_grid_pct=forced["agreement"],
            pc4_grid_exact_pct=forced["exact"],
            pc4_grid_pass50=forced["pass50"],
            pc4_primary_pct=cached["agreement"],
            native_grid_pct=get("accuracy", test="forced", target="pc")["agreement"],
            wall_pct=get("surfaces", surface="wall")["match_pct"],
            floor_pct=get("surfaces", surface="floor")["match_pct"],
            boundary_pct=forced["boundary"],
            mae=forced["mae"],
        )
        print(result[tag], flush=True)
    grid.save("summary", list(result.values()))
    chart(result, "pc4")
    chart(result, "pc")


def chart(stats, target):
    """Verify each illustration against the recorded score before publication."""
    names = views116.SCENES
    cases = [s for s in grid.shots()[0] if s.background and s.name in names]
    assert len(cases) == len(names) == 8
    empty = np.zeros((112, 160, 3), "u1")
    native = target == "pc"
    mode = "native" if native else "pc-4x4"
    frames = {"pc": {s.name: pair(s.pc, empty, mode)[0] for s in cases}}
    views = {
        (r["build"], r["view"]): r["agreement"]
        for r in surface.read("views")
        if r["test"] == "forced" and r["target"] == target
    }
    for tag in grid.ROMS:
        frames[tag], _, _ = grid.capture(tag, cases, "forced")
        for key in names:
            score = scores(frames["pc"][key], frames[tag][key])["match_pct"]
            assert abs(float(views[tag, key]) - score) < 0.0001, (tag, key)

    if native:
        # Show the actual PC detail at 320 px across. Only the *scores*
        # use the 160 × 112 box filter to align the two backgrounds.
        frames["pc"] = {s.name: s.pc for s in cases}
        stats = {k: dict(v) for k, v in stats.items()}
        for row in surface.read("accuracy"):
            if row["test"] == "forced" and row["target"] == target:
                stats[row["build"]].update(
                    pc4_grid_pct=row["agreement"],
                    pc4_grid_exact_pct=row["exact"],
                    boundary_pct=row["boundary"],
                )
    page = Image.new(
        "RGB", (336 * len(frames) + 32, 284 + 274 * len(names) + 80), "#101720"
    )
    draw = ImageDraw.Draw(page)

    def text(x, y, label, size, ink="#e7effa", anchor="la"):
        draw.text((x, y), label, fill=ink, font=font(size), anchor=anchor)

    text(24, 16, TITLE, 32)
    text(
        page.width - 24,
        23,
        "123 matched views     •     160 × 112     •     Game Boy Color",
        21,
        "#afc3d5",
        "ra",
    )
    metrics = (
        ("PC pixel match", "pc4_grid_pct", "%"),
        ("Exact RGB555 match", "pc4_grid_exact_pct", "%"),
        ("Edge pixel match", "boundary_pct", "%"),
        ("Six-route mean FPS", "six_route_mean_fps", ""),
        ("Combat FPS", "combat_fps", ""),
    )
    colors = ("#c1d4e8", *COLORS)
    for j, (tag, label) in enumerate(
        {
            "pc": "PC original   /   320 px" if native else "PC original   /   4 × 4",
            **surface.LABELS,
        }.items()
    ):
        x = 24 + 336 * j
        color = colors[j]
        text(x, 70, label, 24, color)
        draw.rectangle((x, 105, x + 319, 107), fill=color)
        for i, (title, field, unit) in enumerate(metrics):
            value = title if tag == "pc" else fmt(str(stats[tag][field])) + unit
            text(x, 119 + 29 * i, value, 19)
        for i, (key, title) in enumerate(names.items()):
            y = 280 + 274 * i
            text(x, y, title if tag == "pc" else fmt(views[tag, key]) + "%", 20, color)
            image = Image.fromarray(frames[tag][key])
            page.paste(image.resize((320, 224), Image.Resampling.NEAREST), (x, y + 30))
    text(
        24,
        page.height - 73,
        "The PC image is shown at full width and scored at 160 × 112. Matches allow two RGB555 levels per channel. Exact requires zero difference."
        if native
        else "Grid images bypass the primary cache. Each match allows two RGB555 levels per channel. Exact requires zero difference.",
        19,
        "#b4c4d7",
    )
    text(
        24,
        page.height - 43,
        "Gameplay FPS counts completed page flips with both cache layers enabled. The six routes mainly exercise the grid.",
        19,
        "#b4c4d7",
    )
    page.save(OUT / ("pc-native.png" if native else "pc-before-after.png"))


def video():
    # The historical recorder verifies ROM hashes and the number of completed
    # LCD page flips before writing any frame of each recorded segment.
    cols = (len(grid.ROMS) + 1) // 2
    slots = [
        (24 + 504 * (j % cols), 108 + 520 * (j // cols)) for j in range(len(grid.ROMS))
    ]
    size = (24 + 504 * cols, 1110)
    scenes = {
        "curved": "Walking and turning",
        **film.film.SCENES,
    }

    def layout(title, keys, streams):
        page = Image.new("RGB", size, "#0c1219")
        d = ImageDraw.Draw(page)
        d.text((24, 12), title, font=font(28), fill="#f4f6ff")
        d.text(
            (size[0] - 24, 16),
            " + ".join(keys).upper(),
            font=font(23),
            fill="#bbcee0",
            anchor="ra",
        )
        for j, (label, (x, y), (fps, counts, _)) in enumerate(
            zip(surface.LABELS.values(), slots, streams, strict=True)
        ):
            d.text((x, y - 44), label, font=font(24), fill=COLORS[j])
            d.text(
                (x + 480, y - 44),
                f"{fps:.2f} FPS",
                font=font(24),
                fill=COLORS[j],
                anchor="ra",
            )
            d.rectangle((x, y - 12, x + 479, y - 10), fill=COLORS[j])
            d.text(
                (x, y + 439),
                f"{counts['wide']} primary     /     {counts['grid']} grid     /     {counts['live']} live",
                font=font(20),
                fill="#bbcee0",
            )
        if len(slots) % 2:
            # One spare tile in a two-row display. Show motion separately
            # from the game's page flips, which include repeated images.
            x, y = size[0] - 504, slots[-1][1]
            d.text((x, y - 44), "Visible changes", font=font(24), fill="#eaf2fc")
            d.rectangle((x, y - 12, x + 479, y - 10), fill="#829dbb")
            d.rectangle((x, y, x + 479, y + 431), fill="#172331")
            d.text((x + 20, y + 22), "View", font=font(20), fill="#bbcee0")
            for dx, text in ((345, "FPS"), (460, "Max hold")):
                d.text(
                    (x + dx, y + 22), text, anchor="ra", font=font(20), fill="#bbcee0"
                )
            for j, (tag, (_, _, images)) in enumerate(
                zip(grid.ROMS, streams, strict=True)
            ):
                values = film.film.visible(tag, title, images)
                line = y + 71 + 46 * j
                d.text(
                    (x + 20, line), surface.LABELS[tag], font=font(20), fill=COLORS[j]
                )
                d.text(
                    (x + 345, line),
                    f"{values['visible_fps']:.2f}",
                    anchor="ra",
                    font=font(20),
                    fill=COLORS[j],
                )
                d.text(
                    (x + 460, line),
                    f"{values['longest_hold_ms']} ms",
                    anchor="ra",
                    font=font(20),
                    fill=COLORS[j],
                )
            d.text(
                (x + 20, y + 320),
                "Count a change when at least 1% of the\nplayfield updates. Max hold includes time\nspent standing still.",
                spacing=7,
                font=font(19),
                fill="#bbcee0",
            )
        return page

    with (
        patch.multiple(film, layout=layout, SLOTS=slots, SIZE=size),
        patch.object(film.film, "SCENES", scenes),
    ):
        film.run(["motion", "controls"])


def run(task, extra=()):
    labels = LABELS.copy()
    for tag in extra:
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,18}", tag)
            or tag in {*labels, "grid", "pc", "desktop", "pc4"}
            or len(labels) >= len(COLORS)
        ):
            raise ValueError("Choose one different additional ROM name")
        labels[tag] = tag.replace("-", " ").replace("_", " ").title()
    roms = {tag: BEFORE if tag == "before" else OUT / f"{tag}.gbc" for tag in labels}
    tasks = {
        "time": grid.time,
        "controls": grid.boot,
        "scores": measure_images,
        "report": summarize,
        "video": video,
    }
    with (
        patch.multiple(surface, OUT=OUT, ROMS=roms, LABELS=labels),
        surface.experiment(),
    ):
        signature = grid.signature()
        tasks[task]()
        assert signature == grid.signature()
        if task in ("scores", "time", "controls"):
            grid.save("builds-" + task, signature)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task", choices=("time", "controls", "scores", "report", "video")
    )
    parser.add_argument("--extra", nargs="+", action="extend", default=[])
    args = parser.parse_args()
    run(args.task, args.extra)
