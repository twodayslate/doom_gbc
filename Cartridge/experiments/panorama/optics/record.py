"""Record synchronized views from two live instances of the calibration ROM."""

from pathlib import Path
import subprocess
from PIL import Image, ImageDraw, ImageFont
from pyboy import PyBoy
from calibrate import OUT

# Duration in emulated frames, held button, index into the captions below.
SEQUENCE = [
    (78, None, 0),
    (40, "right", 1),
    (22, None, 1),
    (80, "left", 1),
    (22, None, 1),
    (40, "right", 1),
    (44, None, 1),
    (108, "up", 2),
    (70, None, 2),
    (108, "down", 3),
    (54, None, 3),
    (4, "b", 4),
    (86, None, 4),
    (98, "up", 5),
    (64, None, 5),
    (98, "down", 6),
    (22, None, 6),
    (4, "b", 6),
    (66, None, 6),
]
CAPTIONS = [
    ("ALIGNMENT", "Watch the orange diamonds against the cyan guides."),
    ("CAMERA PAN", "The outer diamonds drift on the left and track the guides on the right."),
    ("APPROACH", "The left view draws the center diamond only at 176 units or closer."),
    ("DISTANCE", "The right view keeps the center diamond visible out to 352 units."),
    ("GATE CLOSED", "The gate blocks the distant diamond in both views."),
    ("NEAR SIDE", "At 192 units the diamond reaches the gate and becomes visible on the right."),
    ("GATE TEST", "The diamond moves behind the gate. Opening it reveals the diamond again."),
]
W, H = 1728, 972
TEAL = "#64ead7"
WHITE = "#f1f6fc"


def font(size):
    for name in [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if Path(name).is_file():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default(size=size)


def layout(index):
    img = Image.new("RGB", (W, H), "#0b121f")
    draw = ImageDraw.Draw(img)
    for x, title, detail, color in [
        (40, "Before", "Pinhole projection   /   Fixed range", "#b8c8dc"),
        (888, "After", "Angular projection   /   Size-based range", TEAL),
    ]:
        draw.text((x, 62), title, font=font(47), fill=color, anchor="lm")
        draw.text((x + 800, 64), detail, font=font(26), fill=WHITE, anchor="rm")
        draw.rectangle((x - 2, 116, x + 801, 839), outline="#35445a", width=2)
    label, desc = CAPTIONS[index]
    draw.text((40, 895), label, font=font(25), fill=TEAL, anchor="lm")
    face = font(34)
    assert draw.textlength(desc, font=face) <= W - 326
    draw.text((284, 895), desc, font=face, fill=WHITE, anchor="lm")
    draw.rectangle((40, 946, W - 40, 950), fill="#283b51")
    return img


def record(games, stream):
    for game in games:
        game.set_emulation_speed(0)
        game.tick(180, True)
    games[0].button("a", delay=2)
    for game in games:
        game.tick(12, True)
    assert [g.memory[0xFE01] for g in games] == [31, 24]
    total = sum(n for n, _, _ in SEQUENCE)
    elapsed = 0
    layouts = [layout(index) for index in range(len(CAPTIONS))]
    gate_closed = False
    for n, button, index in SEQUENCE:
        if button == "b":
            gate_closed = not gate_closed
        if button:
            for game in games:
                game.button(button, delay=n)
        for _ in range(n):
            panel = layouts[index].copy()
            for x, game in zip((40, 888), games):
                game.tick(1, True)
                panel.paste(
                    game.screen.image.resize((800, 720), Image.Resampling.NEAREST), (x, 118)
                )
            assert games[0].memory[0xFF43] == games[1].memory[0xFF43]
            elapsed += 1
            ImageDraw.Draw(panel).rectangle(
                (40, 946, 40 + (W - 80) * elapsed // total, 950), fill=TEAL
            )
            stream.write(panel.tobytes())
        if not button:
            # Check the center beacon in sprite memory after the display settles.
            drawn = tuple(bool(g.memory[0xFE10]) for g in games)
            expected = (index == 2, not gate_closed or index == 5)
            # Compare the three range digits on the two window maps.
            assert games[0].memory[0x9C10:0x9C13] == games[1].memory[0x9C10:0x9C13]
            assert drawn == expected, (elapsed, drawn, expected)
    assert games[0].memory[0xFF43] == 48
    print(elapsed, "frames")


def main():
    target = OUT / "optics-comparison.mp4"
    partial = target.with_suffix(".partial.mp4")
    games = [
        PyBoy(str(OUT / "optics.gbc"), window="null", sound_emulated=False, cgb=True)
        for _ in range(2)
    ]
    try:
        with subprocess.Popen(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-s",
                f"{W}x{H}",
                "-r",
                "262144/4389",
                "-i",
                "-",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "14",
                "-preset",
                "veryfast",
                "-movflags",
                "+faststart",
                str(partial),
            ],
            stdin=subprocess.PIPE,
        ) as process:
            record(games, process.stdin)
        if process.returncode:
            raise RuntimeError(f"ffmpeg exited with {process.returncode}")
        partial.replace(target)
        print(target)
    finally:
        for game in games:
            game.stop(save=False)


if __name__ == "__main__":
    main()
