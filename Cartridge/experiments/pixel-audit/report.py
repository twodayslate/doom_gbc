"""Generate local comparison sheets and a self-contained pixel inspector."""

import base64
import csv
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from compare_fast_views import font, NAMES
from frames import OUT, ROMS, shots
from score import difference, GRIDS, pair

UI = Path(__file__).with_name("viewer.html")
BG = "#10151f"
INK = "#f7f9ff"
MUTED = "#aabbd1"
GOOD = "#60e1ca"
MISS = "#ffc15a"
LARGE = "#fc6374"
PASS = "#204b57"
COLORS = [GOOD, PASS, MISS, LARGE]
KEYS = ["Exact", "1–2 levels", "3–5 levels", "6+ levels"]
ORDER = [
    "E1M1",
    "entrance",
    "stairs-bottom",
    "climb-325",
    "climb-235",
    "climb-145",
    "stairs-top",
    "toxic-walkway",
    "door-closed",
    "door-open",
    "computer",
    "edges-003",
]
LABELS = {
    **NAMES,
    "E1M1": "Level start",
    "climb-325": "Stair approach",
    "climb-235": "Mid-climb",
    "climb-145": "Near landing",
    "edges-003": "Close wall",
}


def png(img):
    stream = io.BytesIO()
    Image.fromarray(img).save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def heat(d):
    lut = np.array([list(bytes.fromhex(c[1:])) for c in COLORS], "u1")
    return lut[np.digitize(d, [1, 3, 6])]


def caption(key):
    return LABELS.get(key, key.replace("-", " ").capitalize())


def sheet(views, keys, filename, short=False):
    cols = (
        ["PC reference", "Glide", "Pixel difference"]
        if short
        else ["PC reference", "Relief", "Glide", "Pixel difference"]
    )
    w = 320 * len(cols) + 16 * (len(cols) - 1) + 48
    h = 160 + 276 * len(keys)
    page = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(page)

    def text(x, y, s, n=17, c=INK):
        draw.text((x, y), s, font=font(n), fill=c, anchor="lt")

    text(24, 22, "First level   /   Pixel comparison", 28)
    text(
        24,
        64,
        "4 × 4 PC blocks     •     160 × 112 play area     •     A match allows two levels per RGB555 channel",
        17,
        MUTED,
    )
    for i, (label, color) in enumerate(zip(KEYS, COLORS)):
        x = 24 + i * 156
        draw.rectangle((x, 100, x + 16, 116), fill=color)
        text(x + 26, 101, label, 16)
    for j, key in enumerate(keys):
        pc, frames = views[key]
        a, b = pair(pc, frames["Glide"], "pc-4x4")
        y = 141 + j * 276
        draw.line((24, y, w - 24, y), fill="#2b3749")
        for i, col in enumerate(cols):
            x = 24 + 336 * i
            img = (
                a
                if i == 0
                else heat(difference(a, b))
                if col == "Pixel difference"
                else frames[col]
            )
            if col in frames:
                pct = 100 * np.mean(difference(a, img) <= 2)
                text(x + 227, y + 14, f"{pct:.2f}%", 18, GOOD if pct >= 50 else MISS)
            if i == 0:
                text(x, y + 14, caption(key), 18)
                text(x + 235, y + 15, "PC  /  4×4", 15, MUTED)
            else:
                text(x, y + 14, col, 18)
            page.paste(
                Image.fromarray(img).resize((320, 224), Image.Resampling.NEAREST),
                (x, y + 41),
            )
    page.save(OUT / filename)


def main():
    refs, _ = shots()
    builds = {}
    for name in ROMS:
        with np.load(OUT / f"{name}.npz") as images:
            builds[name] = dict(images)
    views = {
        s.name: (s.pc, {n: imgs[s.name] for n, imgs in builds.items()}) for s in refs
    }
    sheet(
        views,
        ["entrance", "climb-235", "toxic-walkway", "edges-003"],
        "examples.png",
        True,
    )
    sheet(views, ORDER, "before-after.png")
    # One lossless 160 × 112 panel per input and grid. Store shared GBC images once.
    with (OUT / "frames.csv").open() as f:
        scores = {(r["name"], r["build"], r["grid"]): r for r in csv.DictReader(f)}
    data = []
    for s in sorted(
        refs, key=lambda s: ORDER.index(s.name) if s.name in ORDER else len(ORDER)
    ):
        k = s.name
        pc, frames = views[k]
        panels = []
        for grid in GRIDS:
            ref, _ = pair(pc, frames["Glide"], grid)
            panels.append(png(ref))
        for n in ROMS:
            panels.extend([png(frames[n]), png(pair(pc, frames[n], GRIDS[-1])[1])])
        stats = []
        for n in ROMS:
            for grid in GRIDS:
                row = scores[k, n, grid]
                stats.append(
                    [
                        round(float(row[field]), 5)
                        for field in ("match_pct", "exact555_pct", "mirror_pct", "mae")
                    ]
                )
        x, y, yaw, eye = (row[t] for t in ("x", "y", "yaw", "eye"))
        data.append(
            dict(
                key=k,
                title=caption(k),
                group=s.group,
                pose=f"X {x}   Y {y}   Yaw {yaw}   Eye {eye}",
                images=panels,
                stats=stats,
            )
        )
    payload = json.dumps(
        dict(builds=list(ROMS), grids=GRIDS, colors=COLORS, views=data),
        separators=(",", ":"),
    )
    (OUT / "inspect.html").write_text(UI.read_text().replace("/*DATA*/null", payload))


if __name__ == "__main__":
    main()
