"""Side-by-side emulator captures, one video frame per LCD refresh, sound emulation on."""

import argparse
import csv
import subprocess
from unittest.mock import patch
from PIL import Image, ImageDraw
from project import OUT
from routes import EXTRA, headroom, measure
from inspect_views import rom, font

SEQUENCE = [
    ("forward", "Entry hall", "Forward"),
    ("attack", "Two soldiers  /  staged", "Forward + fire"),
    ("climb", "Stairwell", "Forward"),
    ("open", "Moving door", "Use, then forward"),
    ("computer", "Computer room", "Turn + fire"),
    ("ledge", "Elevated enemy", "Forward"),
    ("crossing", "Zigzag walkway", "Turn + fire"),
]
NAMES = ["v89", "dense80"]
LABELS = ["Textured Play   /   v89", "8-unit grid   /   80 samples"]
SIZE = (1328, 704)


def frames():
    rates = {}
    for name in NAMES:
        with (OUT / (name + ".csv")).open() as f:
            rates[name] = {r["test"]: float(r["background"]) for r in csv.DictReader(f)}
    title, small = font(28), font(21)
    for k, scene, keys in SEQUENCE:
        panel = Image.new("RGB", SIZE, "#101620")
        d = ImageDraw.Draw(panel)
        d.text((16, 13), scene, font=title, fill="white")
        d.text((1312, 17), keys, font=small, fill="#b7c7d6", anchor="ra")
        machines = []
        loops = []
        try:
            for i, name in enumerate(NAMES):
                gb, inputs = headroom.init(
                    "textured-play" if name == "v89" else "fast", k, rom(name)
                )
                machines.append(gb)
                if k == "open":
                    inputs = [""] * 16 + ["b"] * 9 + [""] * 44 + ["up"] * 66
                loops.append(measure.steps(gb, inputs))
                x = 16 + 656 * i
                d.text(
                    (x, 58), LABELS[i], font=small, fill="#55e1cf" if i else "#cbd5e1"
                )
                if k != "open":
                    d.text(
                        (x + 640, 58),
                        f"{rates[name][k]:.1f} scene updates/s",
                        font=small,
                        fill="white",
                        anchor="ra",
                    )
            for t in range(len(inputs)):
                for i, gb in enumerate(machines):
                    tick = next(loops[i])
                    assert tick == t + 1
                    lcd = gb.screen.image.convert("RGB")
                    panel.paste(
                        lcd.resize((640, 576), Image.Resampling.NEAREST),
                        (16 + i * 656, 94),
                    )
                yield panel.tobytes()
            print(k, len(inputs), flush=True)
            if k == "open":
                assert all(g.memory[0xC521] > 0 for g in machines)
        finally:
            for g in machines:
                g.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--surfaces", action="store_true", help="compare two dense renderers"
    )
    test = parser.parse_args().surfaces
    if test:
        NAMES = ["dense80", "densePaint"]
        LABELS = ["Before   /   8-unit grid", "After   /   material pass"]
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
        "%dx%d" % SIZE,
        "-framerate",
        "262144/4389",
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "12",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(OUT / ("materials.mp4" if test else "comparison.mp4")),
    ]
    with patch.dict(measure.trials, {**EXTRA, "open": (2288, 496, 0, "", 135)}):
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
            for f in frames():
                enc.stdin.write(f)
        assert enc.returncode == 0
