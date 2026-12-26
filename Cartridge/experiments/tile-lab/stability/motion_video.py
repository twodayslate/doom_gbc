"""Side-by-side LCD recording and optional single-view playback without the old flashes."""

from contextlib import contextmanager
import csv
import subprocess
from PIL import Image, ImageDraw

from evaluate import rom, OUT
from movie import record, font, REFRESH_HZ


@contextmanager
def encode(name, dims, out=OUT):
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        dims,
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
        str(out / name),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        yield writer.stdin
    assert writer.returncode == 0


def run(
    builds=(
        ("expanded", "Before   /   773 views"),
        ("moving", "After   /   815 views"),
    ),
    caption="Experimental cache    /    Same controls on two independent real-time PyBoy runs",
    out=OUT,
    path=rom,
    route_captions=None,
):
    with (
        encode("motion.mp4", "1344x736", out) as comparison,
        encode("after.mp4", "960x864", out) as play,
    ):
        for name, route, keys, n in [
            ("Walking forward", "walk", ["up"], 300),
            ("Climbing the stairs", "stairs", ["up"], 300),
            ("Turning by the walkway", "zigzag", ["right"], 300),
            ("Computer room combat", "fight", ["right", "a"], 300),
        ]:
            frame = Image.new("RGB", (1344, 736), "#111517")
            draw = ImageDraw.Draw(frame)
            draw.text((24, 16), name, font=font(30), fill="#f1f5f4")
            draw.text(
                (1320, 20),
                " + ".join(keys).upper(),
                font=font(23),
                fill="#aec2c7",
                anchor="ra",
            )
            streams = []
            for col, (tag, title) in enumerate(builds):
                color = ("#f5c69c", "#8ee7bd")[col]
                with (out / (tag + "-motion.csv")).open() as fp:
                    scores = {r["route"]: float(r["fps"]) for r in csv.DictReader(fp)}
                stream, fps = record(
                    tag, "climb" if route == "stairs" else route, keys, n, rom=path(tag)
                )
                assert fps == scores[route]
                streams.append(stream)
                x = 24 + 656 * col
                draw.text((x, 64), title, font=font(24), fill=color)
                draw.text(
                    (x + 640, 64),
                    f"{fps:.2f} world FPS",
                    font=font(24),
                    fill=color,
                    anchor="ra",
                )
                draw.rectangle((x, 100, x + 639, 102), fill=color)
            draw.text(
                (24, 698),
                (route_captions or {}).get(route, caption),
                font=font(21),
                fill="#aec2c7",
            )
            for i, (a, b) in enumerate(zip(*streams, strict=True)):
                for j, screen in enumerate((a, b)):
                    frame.paste(
                        screen.resize((640, 576), Image.Resampling.NEAREST),
                        (24 + j * 656, 110),
                    )
                if i == 95:
                    frame.save(out / (route + ".png"))
                comparison.write(frame.tobytes())
                play.write(b.resize((960, 864), Image.Resampling.NEAREST).tobytes())


if __name__ == "__main__":
    run()
