"""Publish the emulator captures locally, with the originals kept out of Git."""

import base64
import csv
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from compare_fast_views import font
from score import difference

OUT = Path("build/shared-v90/four")
CAMS = [
    "Light panels",
    "Lower stairs",
    "Upper landing",
    "Toxic walkway",
    "Closed door",
    "Open door",
    "Computer room",
]
LABELS = dict(
    stock="Current",
    S="Wall slopes",
    E="Sub-tile edges",
    C="Compressed views",
    D="Cached depth",
    SECD="All four",
    P="Paired caches",
    SEP="All four with paired caches",
)


def read(name):
    with (OUT / name).open() as f:
        return list(csv.DictReader(f))


def metrics(a, b):
    return f"{100 * (difference(a, b) <= 2).mean():.2f}%"


def sheet(rows, name, game=False, scale=3):
    w, h = 160 * scale, (144 if game else 112) * scale
    head = 66
    cols = 2 if game else 3
    gap = 16
    canvas = Image.new(
        "RGB",
        (cols * w + (cols + 1) * gap, head + len(rows) * (h + 65) + 16),
        "#101417",
    )
    draw = ImageDraw.Draw(canvas)
    for i, (label, color) in enumerate(
        [
            ("Current cartridge", "#e6e8ec"),
            ("Experimental cartridge", "#7ce0cd"),
            ("PC reference · 4×4", "#edc185"),
        ][:cols]
    ):
        x = gap + i * (gap + w)
        draw.text((x, 16), label, font=font(24), fill=color)
        draw.rectangle((x, 54, x + w - 1, 56), fill=color)
    for j, (tag, k) in enumerate(rows):
        y = head + (h + 65) * j
        pos = gap
        draw.text(
            (pos, y + 10),
            LABELS[tag] + "   /   " + CAMS[k],
            font=font(22),
            fill="#f1f1f2",
        )
        score = (
            metrics(cache["stock"][0][k], ref[k])
            + "  →  "
            + metrics(cache[tag][0][k], ref[k])
        )
        draw.text(
            (canvas.width - gap, y + 12),
            "Background match   " + score,
            font=font(19),
            anchor="ra",
            fill="#afbbc4",
        )
        for i, rgb in enumerate(
            [cache["stock"][int(game)][k], cache[tag][int(game)][k], ref[k]][:cols]
        ):
            canvas.paste(
                Image.fromarray(rgb).resize((w, h), Image.Resampling.NEAREST),
                (pos + i * (w + gap), y + 48),
            )
    canvas.save(OUT / (name + ".png"))


def viewer():
    data = []
    ids = {}

    def png(arr):
        key = arr.tobytes()
        if key not in ids:
            stream = io.BytesIO()
            Image.fromarray(arr).save(stream, format="PNG")
            ids[key] = len(data)
            data.append(
                "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()
            )
        return ids[key]

    frames = {}
    for tag, (bg, fg) in cache.items():
        frames[tag] = {
            "bg": [png(x) for x in bg],
            "fg": [png(x) for x in fg[:7]],
            "score": [metrics(x, y) for x, y in zip(bg, ref, strict=True)],
        }
    offset = {
        r["trial"]: r["world_fps"] for r in read("offset.csv") if r["keys"] == "right"
    }
    for item in summary:
        item["offset"] = offset.get(item["trial"])
    order = ["stock", "S", "E", "C", "D", "SECD", "P", "SEP"]
    summary.sort(
        key=lambda row: order.index(row["trial"])
        if row["trial"] in order
        else len(order)
    )
    model = dict(
        images=data,
        frames=frames,
        summary=summary,
        ref=[png(x) for x in ref],
        labels=LABELS,
        names=CAMS + list(src["names"][7:]),
    )
    html = Path(__file__).with_name("compare.html").read_text()
    (OUT / "compare.html").write_text(
        html.replace("FRAME_DATA", json.dumps(model, separators=(",", ":")))
    )


if __name__ == "__main__":
    src = np.load(OUT / "reference.npz")
    ref = src["pc"]
    summary = read("summary.csv")
    if (OUT / "paired_summary.csv").exists():
        summary += read("paired_summary.csv")
    cache = {}
    for row in summary:
        tag = row["trial"]
        with np.load(OUT / (tag + ".npz")) as f:
            cache[tag] = (f["lcd"], f["actor"])
    sheet([("S", 5), ("E", 1), ("C", 6), ("D", 2), ("SECD", 3)], "trials")
    sheet([("SECD", i) for i in [1, 3, 4, 6]], "game", True)
    sheet([("SECD", i) for i in range(7)], "originals")
    sheet([("S", 2), ("E", 1), ("C", 6), ("D", 5), ("SECD", 3)], "individual", True)
    sheet([("E", 1), ("C", 6), ("SECD", 3)], "highlights", True)
    viewer()
