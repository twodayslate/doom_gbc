"""Record continuous play from Start. All positions follow controller input."""

from contextlib import ExitStack
import io
from PIL import Image, ImageDraw
from pyboy import PyBoy
from motion_video import encode
from movie import font, REFRESH_HZ
import linker
from precompute import OUT, save
from timing import path

BUILDS = [
    ("before", "Live 20", "#fac492"),
    ("dense160", "160 + live 20", "#8fdfbf"),
    ("hybrid", "160 + live 40", "#8dbbf9"),
]
ROUTE = [
    (["up"], 210),
    (["right", "a"], 150),
    (["up", "right"], 150),
    (["up"], 150),
    (["left", "a"], 150),
]


def create(name, stack):
    g = PyBoy(
        io.BytesIO(path(name).read_bytes()),
        window="null",
        sound_emulated=True,
        cgb=True,
    )
    stack.callback(g.stop, save=False)
    g.set_emulation_speed(0)
    g.tick(240, True)
    g.button("start", delay=9)
    g.tick(249, True)
    assert g.memory[0xC1A4] == 1 and g.memory[0xC2FF] == 9
    events = []
    loc = (
        [(linker.BSP, "live")]
        if name == "before"
        else [(linker.HIT, "cached"), (linker.MISS, "live")]
    )
    for h, k in loc:
        g.hook_register(*h, events.append, k)
    return g, events


def run(compare=False):
    builds = (
        [
            BUILDS[0],
            ("dense40", "40 columns", "#a5c7fc"),
            ("dense80", "80 columns", "#c7adff"),
            ("dense160", "160 columns", "#8fdfbf"),
        ]
        if compare
        else BUILDS
    )
    name = "widths" if compare else "controls"
    columns = 2 if compare else 3
    width, height = (1032, 1136) if compare else (1536, 604)
    rows = []
    with (
        ExitStack() as stack,
        encode(name + ".mp4", f"{width}x{height}", OUT) as writer,
    ):
        consoles = [create(name, stack) for name, _, _ in builds]
        held = set()
        for step, (keys, n) in enumerate(ROUTE):
            frame = Image.new("RGB", (width, height), "#0c1219")
            d = ImageDraw.Draw(frame)
            d.text(
                (24, 15), "Continuous play from Start", font=font(29), fill="#f1f4fc"
            )
            d.text(
                (width - 24, 18),
                " + ".join(keys).upper(),
                font=font(24),
                fill="#afc2dc",
                anchor="ra",
            )
            screens = []
            for j, ((tag, title, color), (g, calls)) in enumerate(
                zip(builds, consoles, strict=True)
            ):
                for b in sorted(held - set(keys)):
                    g.button_release(b)
                for b in sorted(set(keys) - held):
                    g.button_press(b)
                calls.clear()
                page = g.memory[0xFF40] & 8
                flips = 0
                pictures = []
                for i in range(n):
                    g.tick(1, True)
                    new = g.memory[0xFF40] & 8
                    flips += new != page
                    page = new
                    pictures.append(g.screen.image.convert("RGB").copy())
                assert g.memory[0xC1A4] == 1
                fps = round(flips * REFRESH_HZ / n, 3)
                hits = calls.count("cached")
                rows.append(
                    dict(
                        build=tag,
                        step=step + 1,
                        keys="+".join(keys),
                        refreshes=n,
                        flips=flips,
                        fps=fps,
                        cached=hits,
                        live=calls.count("live"),
                    )
                )
                screens.append(pictures)
                x = 24 + (j % columns) * 504
                y = 534 * (j // columns)
                d.rectangle((x, y + 93, x + 479, y + 95), fill=color)
                d.text((x, y + 60), title, font=font(23), fill=color)
                d.text(
                    (x + 480, y + 60),
                    f"{fps:.2f} FPS",
                    font=font(23),
                    fill=color,
                    anchor="ra",
                )
                d.text(
                    (x, y + 552),
                    f"{hits} cached    /    {len(calls) - hits} live draws",
                    font=font(21),
                    fill="#bbcee0",
                )
            held = set(keys)
            for i, group in enumerate(zip(*screens, strict=True)):
                for j, im in enumerate(group):
                    frame.paste(
                        im.resize((480, 432), Image.Resampling.NEAREST),
                        (24 + (j % columns) * 504, 104 + 534 * (j // columns)),
                    )
                if i == n // 2:
                    frame.save(OUT / f"{name}-{step + 1}.png")
                writer.write(frame.tobytes())
            print(rows[-len(builds) :], flush=True)
    save(name, rows)


if __name__ == "__main__":
    run()
    if path("dense40").exists() and path("dense80").exists():
        run(compare=True)
