"""Create technical comparisons from unretouched emulator captures."""

import csv
import subprocess
from PIL import Image, ImageDraw
import numpy as np
from encode import D
from report import views
from score import pair
from compare_fast_views import font, NAMES

INK = "#e9eff6"
MUTE = "#b1bfd0"
MINT = "#6becbe"
GOLD = "#ffcb83"
BG = "#0f151c"
HAIR = "#30414f"


def label(im, x, y, s, size, color=INK, right=False):
    ImageDraw.Draw(im).text(
        (x, y), s, fill=color, font=font(size), anchor="rt" if right else "lt"
    )


def panel(im, x, y, pixels, scale):
    im.paste(
        Image.fromarray(pixels).resize(
            (160 * scale, 112 * scale), Image.Resampling.NEAREST
        ),
        (x, y),
    )


def sheets():
    refs, rgb = views()
    with (D / "scenes.csv").open() as f:
        match = {
            (r["name"], r["tag"]): float(r["match_pct"]) for r in csv.DictReader(f)
        }
    for name, columns, keys, scale in [
        (
            "comparison",
            [
                ("PC reference", "pc"),
                ("Previous", "Glide"),
                ("Shared tiles", "rails"),
                ("56 tile updates", "stream"),
            ],
            [0, 1, 2, 3, 4, 5, 6, 37],
            2,
        ),
        (
            "quick",
            [
                ("Previous", "Glide"),
                ("Shared tiles", "rails"),
                ("56 tile updates", "stream"),
            ],
            [1, 3, 6],
            2,
        ),
        (
            "more",
            [
                ("Shared tiles", "rails"),
                ("Lifted shadows", "lit"),
                ("Strong dither", "bold"),
                ("Detail", "detail"),
                ("High contrast", "stream"),
            ],
            [0, 1, 2, 3, 4, 5, 6, 37],
            2,
        ),
    ]:
        stride = 160 * scale + 14
        row = 112 * scale + 44
        w = stride * len(columns) + 30
        image = Image.new("RGB", (w, 120 + row * len(keys)), BG)
        label(image, 22, 20, "GBC     /     Surface detail", 24)
        label(image, w - 22, 23, "Matched cameras     •     160 × 112", 17, MUTE, True)
        for i, (title, tag) in enumerate(columns):
            color = MINT if tag == "rails" else GOLD if tag == "stream" else INK
            x = 22 + stride * i
            label(image, x, 63, title, 20, color)
            desc = {
                "pc": "4 × 4 averaging",
                "Glide": "20-column baseline",
                "rails": "240 patterns   /   5 palettes",
                "stream": "Display test   /   8 palettes",
            }.get(tag, tag.capitalize())
            label(image, x, 89, desc, 15, MUTE)
        for j, k in enumerate(keys):
            y = 116 + j * row
            s = refs[k]
            ImageDraw.Draw(image).line((22, y, w - 22, y), fill=HAIR)
            label(image, 22, y + 9, NAMES.get(s.name, "Courtyard"), 17)
            for i, (_, tag) in enumerate(columns):
                x = 22 + stride * i
                if tag == "pc":
                    p = pair(s.pc, rgb["Glide"][k], "pc-4x4")[0]
                else:
                    p = rgb[tag][k]
                    if name == "comparison":
                        label(
                            image,
                            x,
                            y + 9,
                            f"{match[s.name, tag]:.2f}% match",
                            16,
                            MUTE,
                        )
                panel(image, x, y + 33, p, scale)
        image.save(D / (name + ".png"))


def movie(tag, size, fps, pages):
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{size[0]}x{size[1]}",
        "-framerate",
        fps,
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-crf",
        "12",
        "-movflags",
        "+faststart",
        str(D / (tag + ".mp4")),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for i, page in enumerate(pages):
            if i == 119:
                page.save(D / (tag + "-sample.png"))
            assert page.size == size
            proc.stdin.write(page.tobytes())
        proc.stdin.close()
        assert proc.wait() == 0


def route():
    frames = [np.load(D / "before-move.npz")["frames"]]
    for name in ("rails", "stream"):
        frames.append(
            np.load(D / "transport" / (name + "-move") / "frames.npz")["frames"]
        )
    for j, title in enumerate(
        [
            "Approach to the pool",
            "Entrance turn",
            "Stairwell",
            "Computer room",
            "Zigzag walkway",
        ]
    ):
        for i in range(48):
            canvas = Image.new("RGB", (1512, 516), BG)
            label(canvas, 24, 20, f"0{j + 1}   /   {title}", 26)
            label(
                canvas,
                1488,
                24,
                "Matched camera sweep     •     Scenery only",
                19,
                MUTE,
                True,
            )
            for k, (src, tag, shade) in enumerate(
                zip(
                    frames,
                    [
                        "Before   /   20 columns",
                        "Shared   /   240 patterns",
                        "Display test   /   56 updates",
                    ],
                    [INK, MINT, GOLD],
                )
            ):
                x = 24 + k * 492
                label(canvas, x, 69, tag, 21, shade)
                panel(canvas, x, 105, src[j * 48 + i], 3)
            label(
                canvas,
                24,
                468,
                "Same 20 poses per second for comparison. Playback speed is independent of measured gameplay FPS.",
                18,
                MUTE,
            )
            ImageDraw.Draw(canvas).rectangle(
                (0, 511, 1512 * (j * 48 + i + 1) // 240, 515), fill=MINT
            )
            yield canvas


def scroll():
    # Preserve the complete sequence including both VRAM seams each revolution.
    frames = [
        np.load(D / "pan" / (name + "-local") / "frames.npz")["frames"]
        for name in ["entry", "stairs", "computer", "zigzag"]
    ]
    for i in range(320):
        im = Image.new("RGB", (1032, 846), BG)
        label(im, 24, 18, "Hardware scroll   /   Fixed camera", 24)
        label(im, 1008, 21, "2 pixels per refresh   •   Emulated speed", 18, MUTE, True)
        for j, name in enumerate(
            ["Entrance", "Stairwell", "Computer room", "Zigzag walkway"]
        ):
            x = 24 + 504 * (j % 2)
            y = 64 + 389 * (j // 2)
            label(im, x, y, name, 19, MINT)
            panel(im, x, y + 29, frames[j][i], 3)
        yield im


if __name__ == "__main__":
    sheets()
    movie("motion", (1512, 516), "20", route())
    movie("scroll", (1032, 846), "262144/4389", scroll())
