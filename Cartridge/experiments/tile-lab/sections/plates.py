"""Local visual report. Only numeric summaries and tools go into Git."""

from pathlib import Path
import base64
import json
import io
from PIL import Image, ImageDraw
import numpy as np
from compare_fast_views import font
from score import difference
from samples import OUT, PRIOR
from capture90 import VIEW_SHARED
from measure90 import camera

BLUE = "#84E7CD"
WHITE = "#F1F4F7"
GRAY = "#B7C2C9"
GOLD = "#EAC78B"


def plate(name, title, labels, rows):
    pitch = 480
    gap = 18
    height = rows[0][1][0].shape[0] * 3
    width = len(labels) * (pitch + gap) + gap
    sheet = Image.new("RGB", (width, 116 + (height + 64) * len(rows)), "#101519")
    draw = ImageDraw.Draw(sheet)
    draw.text((gap, 15), title, font=font(32), fill=WHITE)
    for i, label in enumerate(labels):
        x = gap + i * (pitch + gap)
        color = (GRAY, BLUE, GOLD)[i]
        draw.text((x, 67), label, font=font(23), fill=color)
        draw.rectangle((x, 102, x + pitch - 1, 104), fill=color)
    for j, (heading, frames, stat) in enumerate(rows):
        y = 111 + j * (height + 64)
        draw.text((gap, y + 7), heading, font=font(21), fill=WHITE)
        draw.text((width - gap, y + 8), stat, font=font(19), fill=GRAY, anchor="ra")
        for i, lcd in enumerate(frames):
            sheet.paste(
                Image.fromarray(lcd).resize((pitch, height), Image.Resampling.NEAREST),
                (gap + i * (pitch + gap), y + 42),
            )
    sheet.save(OUT / (name + ".png"))


def actors():
    views = [(61, "Across the pool"), (28, "At the bend"), (223, "Looking back")]
    pairs = []
    for path in [PRIOR, OUT / "expanded.gbc"]:
        run = camera(path.read_bytes())
        try:
            frames = []
            for yaw, title in views:
                gb = run.view(3824, 1278, yaw, VIEW_SHARED)
                gb.tick(6, True)
                frames.append(gb.screen.ndarray[:, :, :3].copy())
            pairs.append(frames)
        finally:
            run.gb.stop(save=False)
    plate(
        "walkway",
        "Zigzag path   /   Native gameplay",
        ["Before   ·   324 views", "After   ·   773 views"],
        [
            (
                t,
                [a[j] for a in pairs],
                ("Cached" if yaw == 28 else "Live renderer") + f"   /   angle {yaw}",
            )
            for j, (yaw, t) in enumerate(views)
        ],
    )


def png(pic):
    stream = io.BytesIO()
    Image.fromarray(pic).save(stream, format="PNG")
    return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode(
        "ascii"
    )


def make():
    actors()
    ref = np.load(PRIOR.with_name("reference.npz"))
    before, after = [np.load(OUT / (t + ".npz"))["lcd"] for t in ("P", "expanded")]
    pc = ref["pc"]
    score = [100 * (difference(a, pc) <= 2).mean((1, 2)) for a in (before, after)]
    plate(
        "backgrounds",
        "Hangar   /   Matched cameras",
        ["Before   ·   Paired", "After   ·   Expanded", "PC reference   ·   4 × 4"],
        [
            (
                label,
                [before[i], after[i], pc[i]],
                f"PC match    {score[0][i]:.2f}%   →   {score[1][i]:.2f}%",
            )
            for i, label in [
                (3, "Zigzag path"),
                (83, "Raised walkway"),
                (73, "Courtyard entrance"),
                (65, "Hallway"),
                (7, "Close wall   ·   largest decline"),
            ]
        ],
    )
    data = dict(
        names=ref["names"].tolist(),
        poses=ref["poses"][:, :3].tolist(),
        scores=[[f"{v:.2f}%" for v in line] for line in score],
        panels=[[png(a) for a in frames] for frames in (before, after, pc)],
    )
    change = score[1] - score[0]
    result = (
        f"Background match rose from {score[0].mean():.2f}% to {score[1].mean():.2f}%. "
        f"Of the {len(change)} views, {(change > 0).sum()} improved, {(change < 0).sum()} declined and {(change == 0).sum()} tied."
    )
    page = Path(__file__).with_name("gallery.html").read_text()
    (OUT / "hangar.html").write_text(
        page.replace("/*DATA*/", json.dumps(data)).replace("<!--RESULT-->", result)
    )


if __name__ == "__main__":
    make()
