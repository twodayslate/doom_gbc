"""Record two genuine LCD streams. Abort if any measured segment fails to repeat."""

from contextlib import ExitStack
import csv
import sys

from PIL import Image, ImageDraw

from compare_fast_views import font
from compare_single import controls, OUT, REFRESH_HZ, ROUTE, ROUTES, ROMS, signature
import linker
from measure90 import camera, VIEW_SHARED
from motion_video import encode

SCENES = {
    "offset": "Turning near spawn",
    "climb-offset": "Climbing the stairs",
    "walkway-offset": "Green walkway",
    "combat-offset": "Computer room fight",
}
COLUMNS = {
    "dense160": ("Before", "#ffc686"),
    "single": ("After", "#91efd6"),
}


def read(name):
    with (OUT / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def controller():
    expected = {(row["build"], int(row["step"])): row for row in read("controls")}
    with ExitStack() as stack:
        runs = {}
        for tag in COLUMNS:
            runs[tag] = controls(tag, record=True)
            stack.callback(runs[tag].close)
        for i, (keys, n) in enumerate(ROUTE, 1):
            streams = []
            for tag, run in runs.items():
                row, frames = next(run)
                ref = expected[tag, i]
                assert len(frames) == n and all(
                    int(ref[k]) == v for k, v in row.items()
                )
                streams.append((float(ref["fps"]), row["hits"], row["misses"], frames))
            yield f"Continuous play    /    {i} of {len(ROUTE)}", keys, streams


def scene(tag, name, row):
    pose, keys, n = ROUTES[name]
    run = camera(ROMS[tag].read_bytes())
    try:
        gb = run.view(*pose, VIEW_SHARED)
        events = []
        gb.hook_register(*linker.HIT, events.append, "hit")
        gb.hook_register(*linker.MISS, events.append, "miss")
        page = gb.memory[0xFF40] & 8
        flips = 0
        frames = []
        for key in keys:
            gb.button_press(key)
        for _ in range(n):
            gb.tick(1, True)
            new = gb.memory[0xFF40] & 8
            flips += new != page
            page = new
            frames.append(gb.screen.image.convert("RGB").copy())
        fps = round(flips * REFRESH_HZ / n, 3)
        assert fps == float(row["fps"]) and gb.memory[0xC1A4] == 1
        assert events.count("hit") == int(row["wide"]) == 0
        assert events.count("miss") == int(row["live"]) > 0
        return fps, 0, len(events), frames
    finally:
        run.gb.stop(save=False)


def motion():
    expected = {(row["build"], row["route"]): row for row in read("timing")}
    for name, title in SCENES.items():
        streams = [scene(tag, name, expected[tag, name]) for tag in COLUMNS]
        yield title, ROUTES[name][1], streams


def draw(name, segments):
    count = 0
    with encode(name + ".mp4", "1032x608", OUT) as writer:
        for i, (title, keys, streams) in enumerate(segments, 1):
            frame = Image.new("RGB", (1032, 608), "#0c1219")
            d = ImageDraw.Draw(frame)
            d.text((24, 14), title, font=font(28), fill="#f4f6ff")
            d.text(
                (1008, 17),
                " + ".join(keys).upper(),
                font=font(24),
                fill="#bbcee0",
                anchor="ra",
            )
            for j, ((label, color), (fps, hits, misses, _)) in enumerate(
                zip(COLUMNS.values(), streams, strict=True)
            ):
                x = 24 + j * 504
                d.rectangle((x, 93, x + 479, 95), fill=color)
                heading = (
                    label + "   /   " + ("stock" if j == 0 else "Relay") + " fallback"
                )
                d.text((x, 59), heading, font=font(22), fill=color)
                d.text(
                    (x + 480, 59),
                    f"{fps:.2f} FPS",
                    font=font(22),
                    fill=color,
                    anchor="ra",
                )
                d.text(
                    (x, 554),
                    f"{hits} cache hits     /     {misses} live draws",
                    font=font(21),
                    fill="#bbcee0",
                )
            for k, pictures in enumerate(zip(*(s[-1] for s in streams), strict=True)):
                for j, source in enumerate(pictures):
                    frame.paste(
                        source.resize((480, 432), Image.Resampling.NEAREST),
                        (24 + 504 * j, 104),
                    )
                if k == len(streams[0][-1]) // 2:
                    frame.save(OUT / f"{name}-{i}.png")
                writer.write(frame.tobytes())
                count += 1
    print(
        name,
        count,
        "LCD refreshes",
        round(count / REFRESH_HZ, 3),
        "seconds",
        flush=True,
    )


def run(args):
    builds = signature()
    assert builds == [dict(r, size=int(r["size"])) for r in read("builds")], (
        "Run compare_single.py first"
    )
    tasks = {"controls": controller, "motion": motion}
    for task in args or tasks:
        draw(task, tasks[task]())
    assert builds == signature()


if __name__ == "__main__":
    run(sys.argv[1:])
