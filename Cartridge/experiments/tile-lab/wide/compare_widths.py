"""Aligned LCD comparisons. Only the desktop column is projected at runtime on the host."""

import numpy as np
from PIL import Image, ImageDraw
from compare_fast_views import font
from score import pair, scores
from matched import capture, LANDMARKS, scores as compare
from capture90 import shots
from precompute import BASE, OUT, WIDTHS, save
from timing import path

LABELS = {
    "before": "Live 20",
    "w20": "Baked 20",
    "w40": "40 columns",
    "w80": "80 columns",
    "w160": "160 columns",
    "desktop": "Desktop",
    "pc": "PC   /   4 × 4",
}
GROUPS = ["before"] + ["w" + str(i) for i in WIDTHS]


def sheet(buffers, tags, labels, filename, scale=2):
    frames = buffers[tags[0]]
    height = next(iter(frames.values())).shape[0] * scale
    width = 160 * scale
    page = Image.new(
        "RGB",
        (36 + len(tags) * (width + 14), 92 + len(labels) * (height + 42)),
        "#0c1219",
    )
    draw = ImageDraw.Draw(page)
    for col, tag in enumerate(tags):
        color = (
            "#f8c38c"
            if col == 0
            else "#a1c8ff"
            if tag in ("pc", "desktop")
            else "#8eedc8"
        )
        x = 24 + col * (width + 14)
        draw.text((x, 17), LABELS.get(tag, tag), fill=color, font=font(25))
        draw.rectangle((x, 55, x + width - 1, 57), fill=color)
        for row, (name, title) in enumerate(labels):
            y = 70 + row * (height + 42)
            if col == 0:
                draw.text((x, y), title, fill="#dce8f4", font=font(20))
            im = Image.fromarray(buffers[tag][name])
            page.paste(
                im.resize((width, height), Image.Resampling.NEAREST), (x, y + 30)
            )
    page.save(OUT / (filename + ".png"))


def run(tags=GROUPS, prefix=""):
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    desktop, poses = capture(BASE, cases, desktop=True)
    pc = {s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases}
    raw = {
        s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), "native")[0] for s in cases
    }
    buffers = {"desktop": desktop, "pc": pc}
    summary = []
    detail = []
    for tag in tags:
        actual, other = capture(path(tag), cases)
        assert poses == other
        buffers[tag] = actual
        for target, ref in [("desktop", desktop), ("pc4", pc), ("pc", raw)]:
            totals = compare(cases, ref, actual, tag)
            print(target, totals, flush=True)
            summary.append(dict(target=target, **totals))
            for s in cases:
                row = scores(ref[s.name], actual[s.name])
                detail.append(
                    dict(
                        build=tag,
                        target=target,
                        view=s.name,
                        agreement=round(row["match_pct"], 4),
                        exact=round(row["exact555_pct"], 4),
                    )
                )
    save(prefix + "accuracy", summary)
    save(prefix + "views", detail)
    labels = list(zip([s.name for s in cases[:7]], LANDMARKS[1:8], strict=True))
    sheet(buffers, tags + ["desktop", "pc"], labels, prefix + "compare")
    sheet(
        buffers, [tags[0], tags[-1], "desktop", "pc"], labels, prefix + "before-after"
    )
    for tag in [*tags, "desktop"]:
        actual, p = capture(
            path(tag) if tag != "desktop" else BASE,
            cases[:7],
            actors=True,
            desktop=tag == "desktop",
        )
        assert all(poses[n] == p[n] for n in p)
        buffers[tag] = actual
    names = list(zip(buffers["desktop"], LANDMARKS, strict=True))
    sheet(buffers, tags + ["desktop"], names, prefix + "actors")
    sheet(buffers, [tags[0], tags[-1], "desktop"], names, prefix + "game", 3)
    sheet(
        buffers,
        [tags[0], tags[-1]],
        [names[i] for i in [0, 2, 4, 7]],
        prefix + "compact",
    )


if __name__ == "__main__":
    run()
