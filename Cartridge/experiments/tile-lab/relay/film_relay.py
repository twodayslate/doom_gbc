"""Three independent native LCD streams with identical controls at normal speed."""

from contextlib import ExitStack
import csv
import sys

from PIL import Image, ImageDraw
from benchmark_fps import REFRESH_HZ
from compare_fast_views import font
from motion_video import encode
from movie import record
from freeplay import ROUTE
from bench_relay import controls, LABELS, OUT, ROMS, save, signature

COLORS = {"dense160": "#ffc483", "r20": "#88e7bd", "r40": "#93c7ff"}
DIMS = (1536, 604)
SCENES = [
    ("Walking from spawn", "walk", ["up"]),
    ("Climbing the stairs", "climb", ["up"]),
    ("Turning by the green walkway", "zigzag", ["right"]),
    ("Computer room combat", "fight", ["right", "a"]),
    ("Turn 32 units from spawn", "offset", ["right"]),
]


def scenes():
    scores = []
    for title, name, keys in SCENES:
        streams = []
        for tag in COLORS:
            frames, fps = record(tag, name, keys, 300, rom=ROMS[tag])
            assert len(frames) == 300
            scores.append(
                dict(
                    build=tag,
                    scene=name,
                    keys="+".join(keys),
                    refreshes=len(frames),
                    fps=fps,
                )
            )
            streams.append((fps, frames))
        yield title, name, keys, streams
    save("motion", scores)


def controller():
    # Start every cartridge independently and leave the emulator running
    # between segments. Verify each page count against the earlier bench.
    with (OUT / "controls.csv").open() as f:
        expected = {
            (r["build"], int(r["step"])): int(r["flips"]) for r in csv.DictReader(f)
        }
    with ExitStack() as stack:
        runs = {}
        for tag in COLORS:
            run = controls(tag, True)
            stack.callback(run.close)
            runs[tag] = run
        for i, (keys, n) in enumerate(ROUTE, 1):
            streams = []
            for tag, run in runs.items():
                row, frames = next(run)
                assert len(frames) == n and row["flips"] == expected[tag, i]
                streams.append((row["fps"], frames))
            yield (
                f"Continuous play from Start    /    {i} of {len(ROUTE)}",
                f"phase-{i}",
                keys,
                streams,
            )


def draw(name, segments):
    width, height = DIMS
    count = 0
    with encode(name + ".mp4", f"{width}x{height}", OUT) as writer:
        for title, filename, keys, streams in segments:
            frame = Image.new("RGB", DIMS, "#0c1219")
            canvas = ImageDraw.Draw(frame)
            canvas.text((24, 14), title, font=font(29), fill="#f2f3fa")
            canvas.text(
                (width - 24, 18),
                " + ".join(keys).upper(),
                font=font(24),
                fill="#bbcee0",
                anchor="ra",
            )
            for j, ((tag, color), (fps, frames)) in enumerate(
                zip(COLORS.items(), streams, strict=True)
            ):
                x = 24 + j * 504
                canvas.rectangle((x, 93, x + 479, 95), fill=color)
                header = "160 cache / 20 live" if tag == "dense160" else LABELS[tag]
                canvas.text((x, 59), header, font=font(23), fill=color)
                canvas.text(
                    (x + 480, 59),
                    f"{fps:.2f} world FPS",
                    fill=color,
                    font=font(22),
                    anchor="ra",
                )
            canvas.text(
                (24, 552),
                "PyBoy    /    Same input in three independent runs    /    Native LCD refresh rate",
                font=font(21),
                fill="#bbcee0",
            )
            for i, shots in enumerate(zip(*(seq for _, seq in streams), strict=True)):
                for j, image in enumerate(shots):
                    frame.paste(
                        image.resize((480, 432), Image.Resampling.NEAREST),
                        (24 + j * 504, 104),
                    )
                if i == len(streams[0][1]) // 2:
                    frame.save(OUT / (filename + ".png"))
                writer.write(frame.tobytes())
                count += 1
    print(name, count, "refreshes", round(count / REFRESH_HZ, 3), "seconds", flush=True)


def run(args):
    tasks = {"controls": controller, "motion": scenes}
    start = signature()
    with (OUT / "builds.csv").open() as f:
        assert {r["build"]: r["sha256"] for r in csv.DictReader(f)} == {
            r["build"]: r["sha256"] for r in start
        }, "Run bench_relay.py for the current builds first"
    for name in args or tasks:
        draw(name, tasks[name]())
    assert start == signature(), "Build changed while recording"


if __name__ == "__main__":
    run(sys.argv[1:])
