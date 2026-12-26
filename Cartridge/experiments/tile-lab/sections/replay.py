"""Side-by-side native LCD evidence. All timing assertions use world pages."""

import csv
import subprocess
from PIL import Image, ImageDraw

from movie import REFRESH_HZ, record, font
from samples import OUT, PRIOR


def run():
    with (OUT / "timing.csv").open() as fp:
        fps = {
            (r["trial"], r["route"]): float(r["world_fps"]) for r in csv.DictReader(fp)
        }
    screens = [
        ("Zigzag path", "zigzag", ["right"], 300),
        ("Walk from spawn", "early", ["up"], 120),
        ("Climb the stairs", "climb", ["up"], 120),
        ("Computer room", "fight", ["right", "a"], 300),
        ("Turning and firing at spawn", "fire", ["right", "a"], 300),
    ]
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
        "1344x738",
        "-r",
        str(REFRESH_HZ),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "14",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(OUT / "comparison.mp4"),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for title, route, controls, length in screens:
            sheet = Image.new("RGB", (1344, 738), "#121619")
            draw = ImageDraw.Draw(sheet)
            draw.text((24, 16), title, font=font(31), fill="#e9eeff")
            draw.text(
                (1320, 20),
                " + ".join(controls).upper(),
                font=font(22),
                fill="#b5c6c8",
                anchor="ra",
            )
            streams = []
            for j, (tag, path, name, tint) in enumerate(
                [
                    ("P", PRIOR, "Before   /   324 views", "#e1e7e6"),
                    (
                        "expanded",
                        OUT / "expanded.gbc",
                        "After   /   773 views",
                        "#7fe4c4",
                    ),
                ]
            ):
                frames, rate = record(tag, route, controls, length, rom=path)
                assert rate == fps[tag, route]
                streams.append(frames)
                x = 24 + 656 * j
                draw.text((x, 66), name, font=font(24), fill=tint)
                draw.text(
                    (x + 640, 66),
                    f"{rate:.2f} world FPS",
                    font=font(24),
                    fill=tint,
                    anchor="ra",
                )
                draw.rectangle((x, 101, x + 639, 103), fill=tint)
            draw.text(
                (24, 700),
                "PyBoy   /   Real time   /   Same held controls, independent game timing",
                font=font(20),
                fill="#b5c6c8",
            )
            for pair in zip(*streams, strict=True):
                for j, pic in enumerate(pair):
                    sheet.paste(
                        pic.resize((640, 576), Image.Resampling.NEAREST),
                        (24 + 656 * j, 111),
                    )
                writer.stdin.write(sheet.tobytes())
    assert writer.returncode == 0


if __name__ == "__main__":
    run()
