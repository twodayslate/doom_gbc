"""Reproduce measured motion and controller segments on the five cartridges.

Record at the native refresh rate. Every image is an unmodified 160x144 LCD
scaled 3x with nearest neighbour sampling. Run the corresponding comparison
task first (time for motion, controls for controls).
"""

import sys
from unittest.mock import patch

from PIL import Image, ImageDraw

import compare_columns90 as columns
import compare_grid90 as grid
from compare_fast_views import font
import film_grid90 as film

SIZE = (1536, 1064)
COLORS = ("#ffc686", "#91efd6", "#9acaff", "#bfb5ff", "#f5acd3")
SLOTS = [(24 + 504 * (j % 3), 108 + 504 * (j // 3)) for j in range(6)]


def layout(title, keys, streams):
    frame = Image.new("RGB", SIZE, "#0c1219")
    draw = ImageDraw.Draw(frame)
    draw.text((24, 12), title, font=font(30), fill="#f4f6ff")
    draw.text(
        (1512, 14), " + ".join(keys).upper(), font=font(26), fill="#bbcee0", anchor="ra"
    )
    left, top = SLOTS[-1]
    draw.text((left, top - 47), "Cache lookups", font=font(24), fill="#f4f6ff")
    draw.rectangle((left, top - 12, left + 479, top - 10), fill="#7291aa")
    draw.rectangle((left, top, left + 479, top + 431), fill="#141f2a")
    for x, text in zip([316, 390, 460], ["160 hit", "Grid", "Live"], strict=True):
        draw.text(
            (left + x, top + 24), text, anchor="ra", font=font(20), fill="#bbcee0"
        )
    for j, (label, color, (fps, counts, _)) in enumerate(
        zip(columns.LABELS.values(), COLORS, streams, strict=True)
    ):
        x, y = SLOTS[j]
        draw.text((x, y - 47), label, font=font(24), fill=color)
        draw.text(
            (x + 480, y - 47), f"{fps:.2f} FPS", anchor="ra", font=font(24), fill=color
        )
        draw.rectangle((x, y - 12, x + 479, y - 10), fill=color)
        line = top + 70 + 47 * j
        draw.text((left + 20, line), label, font=font(21), fill=color)
        for dx, key in zip([316, 390, 460], ["wide", "grid", "live"], strict=True):
            draw.text(
                (left + dx, line),
                str(counts[key]),
                anchor="ra",
                font=font(21),
                fill=color,
            )
    draw.line((left + 20, top + 310, left + 460, top + 310), fill="#385164", width=2)
    draw.text(
        (left + 20, top + 332),
        "FPS counts page flips in this segment.",
        font=font(20),
        fill="#d1e2f2",
    )
    draw.text(
        (left + 20, top + 371),
        "Same controls and duration on all ROMs.",
        font=font(20),
        fill="#d1e2f2",
    )
    return frame


def draw(name, segments):
    count = 0
    continuous = {tag: [] for tag in columns.ROMS}
    stats = []
    dims = f"{SIZE[0]}x{SIZE[1]}"
    with film.encode(name + ".mp4", dims, columns.OUT) as writer:
        for i, (title, keys, streams) in enumerate(segments, 1):
            for tag, (_, _, images) in zip(columns.ROMS, streams, strict=True):
                if name == "controls":
                    continuous[tag].extend(images)
                else:
                    stats.append(film.visible(tag, list(film.SCENES)[i - 1], images))
            frame = layout(title, keys, streams)
            for k, pictures in enumerate(zip(*(s[-1] for s in streams), strict=True)):
                for j, source in enumerate(pictures):
                    assert source.size == (160, 144)
                    frame.paste(
                        source.resize((480, 432), Image.Resampling.NEAREST), SLOTS[j]
                    )
                if k == len(streams[0][-1]) // 2:
                    frame.save(columns.OUT / f"{name}-{i}.png")
                writer.write(frame.tobytes())
                count += 1
    if name == "controls":
        stats = [
            film.visible(tag, "controls", frames) for tag, frames in continuous.items()
        ]
    grid.save("visible-" + name, stats)
    print(
        name,
        count,
        "LCD refreshes",
        round(count / grid.REFRESH_HZ, 3),
        "seconds",
        flush=True,
    )


def run(args):
    tasks = {"controls": ("controls", film.controller), "motion": ("time", film.motion)}
    with (
        columns.experiment(),
        patch.object(film, "ROMS", columns.ROMS),
        patch.object(film, "COLUMNS", columns.LABELS),
        patch.object(film, "OUT", columns.OUT),
        patch.object(film, "watch", columns.watch),
    ):
        builds = grid.signature()
        for task in args or tasks:
            test, segments = tasks[task]
            assert builds == [
                dict(r, size=int(r["size"])) for r in film.read("builds-" + test)
            ], f"Run compare_columns90.py {test} first"
            draw(task, segments())
            assert builds == grid.signature()


if __name__ == "__main__":
    run(sys.argv[1:])
