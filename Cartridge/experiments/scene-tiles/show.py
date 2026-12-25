"""Matched-input 60 Hz video and native, unretouched GBC screenshots."""

import csv
import subprocess
from pathlib import Path

from bench import REFRESH_HZ, game, rom, runs, script, steps
from PIL import Image, ImageDraw, ImageFont
from scene import Camera, D, m, points
from test_cartridge import position

ink = "#f4f6f8"
mute = "#b3bfce"
accent = "#8debc1"
bg = "#10151c"


def font(size, bold=False):
    for file in (
        Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu")
        / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
    ):
        if file.exists():
            return ImageFont.truetype(str(file), size)
    return ImageFont.load_default(size=size)


def comparison():
    cases = [("entry", 192), ("entry", 216), ("zigzag", 9)]
    tags = ["v84", "pilot", "atlas"]
    sheet = Image.new("RGB", (1512, 1162), bg)
    draw = ImageDraw.Draw(sheet)
    draw.text((26, 17), "E1M1    /    Shared tile study", font=font(32, True), fill=ink)
    draw.text(
        (1484, 25), "160 × 112 viewport    •    3× scale", anchor="ra", font=font(20), fill=mute
    )
    for i, tag in enumerate(tags):
        x = 24 + 492 * i
        color = accent if tag == "atlas" else ink
        draw.text(
            (x, 78),
            ["v84   /   Original", "Trial 1   /   Solid tiles", "Trial 2   /   Shared floor layer"][
                i
            ],
            font=font(23, True),
            fill=color,
        )
        cam = Camera(rom(tag), m, 1, sound=True, readiness_refreshes=900)
        try:
            for j, (name, yaw) in enumerate(cases):
                gb = cam.view(*points[name], yaw, 5)
                gb.tick(8, True)
                assert position(gb) == tuple(points[name]) and gb.memory[0xC197] == yaw
                scene = gb.screen.image.crop((0, 0, 160, 112))
                scene.save(D / f"{tag}-{name}-{yaw}-play.png")
                sheet.paste(scene.resize((480, 336), 0), (x, 114 + j * 344))
        finally:
            cam.gb.stop(save=False)
    sheet.save(D / "comparison.png")


def record():
    tags = ("v84", "atlas")
    reports = [list(csv.DictReader((D / f"{tag}.csv").open())) for tag in tags]
    target = D / "comparison.mp4"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "1328x688",
        "-framerate",
        "4194304/70224",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "12",
        "-movflags",
        "+faststart",
        str(target),
    ]
    scenes = [
        (1, "Entry walk"),
        (3, "Computer room   /   Turn and fire"),
        (9, "Zigzag   /   Turn and fire"),
        (15, "Computer room   /   Advance and fire"),
        (10, "Zigzag   /   Advance"),
    ]
    shots = 0
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
        try:
            for cut, (i, label) in enumerate(scenes, 1):
                name, angle, keys, n = runs[i]
                games = [game(rom(tag), name, angle) for tag in tags]
                panel = Image.new("RGB", (1328, 688), bg)
                d = ImageDraw.Draw(panel)
                d.text((16, 11), f"0{cut}    /    {label}", font=font(29, True), fill=ink)
                d.text(
                    (1312, 15),
                    keys.upper().replace("+", " + "),
                    anchor="ra",
                    font=font(22, True),
                    fill=mute,
                )
                pages = []
                flips = [0, 0]
                for j, gb in enumerate(games):
                    x = 16 + j * 656
                    d.text(
                        (x, 56),
                        ["v84", "Shared tiles"][j],
                        font=font(24, True),
                        fill=[ink, accent][j],
                    )
                    d.text(
                        (x + 640, 56),
                        f"{float(reports[j][i]['world']):.2f} world updates/s",
                        anchor="ra",
                        font=font(23),
                        fill=mute,
                    )
                    pages.append(gb.memory[0xFF40] & 8)
                frames = 0
                try:
                    for a, b in zip(*(steps(g, script(runs[i])) for g in games)):
                        assert a == b
                        for j, gb in enumerate(games):
                            p = gb.memory[0xFF40] & 8
                            flips[j] += p != pages[j]
                            pages[j] = p
                            panel.paste(
                                gb.screen.image.convert("RGB").resize((640, 576), 0),
                                (16 + j * 656, 96),
                            )
                        if a == 30:
                            panel.save(D / f"cut{cut}.png")
                        enc.stdin.write(panel.tobytes())
                        frames += 1
                    assert n == frames
                    for j in range(2):
                        assert round(flips[j] * REFRESH_HZ / n, 2) == float(reports[j][i]["world"])
                    shots += frames
                    print(label, frames, flips, flush=True)
                finally:
                    for gb in games:
                        gb.stop(save=False)
        finally:
            enc.stdin.close()
        assert enc.wait() == 0
    print(shots, "refreshes")


if __name__ == "__main__":
    comparison()
    record()
