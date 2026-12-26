"""Export matched emulator stills and a refresh-for-refresh motion comparison."""

import csv
import struct
from pathlib import Path
import subprocess
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
from benchmarks import ALL, EXTRA, measure, headroom, rom, write_rows
from inspect_views import OUT, references, font, errors, capture, Mission, wad, Camera
from record import SEQUENCE

BG = "#10151d"
MUTED = "#afc0d1"
TEAL = "#64e1c2"
GOLD = "#ffd296"
LABELS = [
    "Before",
    "1   Shared library",
    "2   Tile reuse",
    "3   Edge priority",
    "4   More positions",
    "Control   /   Old tiles",
]
AREAS = [
    "Entry hall",
    "Entrance shutter",
    "Stairwell",
    "Upper landing",
    "Zigzag path",
    "Closed door",
    "Open door",
    "Computer room",
    "Corridor",
    "Door approach",
    "Ledge approach",
]
EXTRAS = {
    "hall": (2125, 1178, 190),
    "bend": (2092, 536, 253),
    "ledge": (3940, 1350, 28),
}
VIDEO = [ALL[0], "Coverage", "Packed"]


def rates(data="patterns-times.csv"):
    with (OUT / data).open() as f:
        return {
            (r["tag"], r["test"]): float(r["background"]) for r in csv.DictReader(f)
        }


def text(d, x, y, s, size, color="white", anchor="la"):
    d.text((x, y), s, font=font(size), fill=color, anchor=anchor)


def stills(name):
    frames = capture(name)
    data = rom(name)
    mission = Mission(data, wad, 1)
    camera = Camera(data, mission, 1, sound=False, readiness_refreshes=900)
    try:
        for key, coords in EXTRAS.items():
            g = camera.view(*coords, 5, hidden=range(mission.objects))
            g.tick(6, True)
            assert (
                *struct.unpack("<HH", bytes(g.memory[0xC182:0xC186])),
                g.memory[0xC197],
            ) == coords
            frames[key] = g.screen.image.convert("RGB").crop((0, 0, 160, 112))
    finally:
        camera.gb.stop(save=False)
    return frames


def gallery(frames, idx, tags, path, scale):
    w = 160 * scale
    h = 112 * scale
    image = Image.new("RGB", (18 + (w + 16) * len(idx), 72 + (h + 48) * len(tags)), BG)
    d = ImageDraw.Draw(image)
    for j, col in enumerate(idx):
        x = 18 + (w + 16) * j
        label = "PC reference" if col == -1 else LABELS[col]
        text(d, x, 18, label, 22, TEAL if col == 4 else GOLD if col == 5 else "white")
        for r, tag in enumerate(tags):
            y = 62 + (h + 48) * r
            if not j:
                text(d, x, y, AREAS[list(frames[0]).index(tag)], 18, MUTED)
            image.paste(
                frames[col][tag].resize((w, h), Image.Resampling.NEAREST), (x, y + 28)
            )
    image.save(OUT / (path + ".png"))


def differences(a, b):
    return (np.asarray(a) != np.asarray(b)).any(2)


def pairs(frames):
    tests = [
        ("toxic-walkway", "Zigzag path", "crossing"),
        ("E1M1", "Entry hall", "turn"),
        ("stairs-bottom", "Stairwell", "climb"),
        ("hall", "Corridor", "corridor"),
    ]
    desc = [
        "Shared library",
        "Reuse tiles in VRAM",
        "Prioritize edges",
        "Add camera positions",
    ]
    speeds = rates()
    image = Image.new("RGB", (1328, 4 * 390 + 88), BG)
    d = ImageDraw.Draw(image)
    text(d, 22, 14, "Four renderer tests", 30)
    text(
        d,
        1300,
        23,
        "Matched poses   /   3× LCD pixels   /   FPS from motion trials",
        19,
        MUTED,
        "ra",
    )
    for i, (tag, room, key) in enumerate(tests):
        a, b = frames[i][tag], frames[i + 1][tag]
        y = 72 + i * 390
        x = 24
        d.line((x, y - 5, 1304, y - 5), fill="#344150", width=1)
        text(d, x, y + 20, f"0{i + 1}    {room}", 21, MUTED)
        text(d, x, y + 61, desc[i], 25)
        trial = ["Turn and fire", "Turn", "Climb", "Walk"][i]
        text(d, x, y + 122, trial + "   /   FPS", 18, MUTED)
        text(
            d,
            x,
            y + 151,
            f"{speeds[ALL[i], key]:.2f}   →   {speeds[ALL[i + 1], key]:.2f}",
            29,
            TEAL,
        )
        changed = differences(a, b).sum()
        text(d, x, y + 230, "Changed pixels", 18, MUTED)
        text(d, x, y + 258, f"{changed:,} of 17,920", 22)
        for j, shot in enumerate([a, b]):
            xx = 330 + 493 * j
            text(d, xx, y + 9, ["Before", "After"][j], 17, TEAL if j else MUTED)
            image.paste(shot.resize((480, 336), Image.Resampling.NEAREST), (xx, y + 36))
    image.save(OUT / "patterns-pairs.png")


def compare():
    ref = references(Path("build/source-bsp/pc-reference"))
    frames = [stills(n) for n in ALL] + [ref]
    values = []
    tags = list(frames[0])
    for i, name in enumerate(ALL):
        for tag in tags:
            a = frames[i][tag]
            before = frames[i - 1][tag] if i else a
            v, t = errors(ref[tag], a) if tag in ref else ("", "")
            values.append(
                dict(
                    build=name,
                    view=tag,
                    mae=v,
                    tile_mae=t,
                    changed_vs_previous=int(differences(before, a).sum()),
                )
            )
            if name == "Reuse" or (
                name in ("Coverage", "Packed") and tag not in EXTRAS
            ):
                assert not differences(
                    frames[0 if name == "Packed" else i - 1][tag], a
                ).any(), (tag, name)
    write_rows(OUT / "patterns-images.csv", values)
    gallery(frames, [-1, 0, 4], tags[:8], "patterns-reference", 3)
    gallery(frames, range(6), tags, "patterns-all", 2)
    pairs(frames)


def movie(
    names=VIDEO,
    labels=("Before", "All four changes", "More positions, old tiles"),
    filename="patterns.mp4",
    data="patterns-times.csv",
    runs=None,
):
    speeds = rates(data)
    size = (16 + 496 * len(names), 554)
    runs = runs or [
        *SEQUENCE[:3],
        ("corridor", "Corridor", "Forward"),
        ("bend", "Door approach", "Turn"),
        *SEQUENCE[3:],
    ]
    command = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "%dx%d" % size,
        "-framerate",
        "262144/4389",
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "12",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(OUT / filename),
    ]
    with (
        patch.dict(measure.trials, {**EXTRA, "open": (2288, 496, 0, "", 135)}),
        subprocess.Popen(command, stdin=subprocess.PIPE) as enc,
    ):
        for n, (key, title, action) in enumerate(runs):
            machines = []
            loops = []
            image = Image.new("RGB", size, BG)
            d = ImageDraw.Draw(image)
            text(d, 16, 12, f"{n + 1:02}    {title}", 28)
            text(
                d,
                size[0] - 16,
                18,
                action + "    /    Real time    /    Scene FPS",
                21,
                MUTED,
                "ra",
            )
            try:
                for i, name in enumerate(names):
                    g, keys = headroom.init("fast", key, rom(name))
                    machines.append(g)
                    if key == "open":
                        keys = [""] * 16 + ["b"] * 9 + [""] * 44 + ["up"] * 66
                    loops.append(measure.steps(g, keys))
                    x = 16 + 496 * i
                    text(
                        d,
                        x,
                        63,
                        labels[i],
                        22,
                        ["white", TEAL, GOLD][i],
                    )
                    if key != "open":
                        text(
                            d,
                            x + 480,
                            63,
                            f"{speeds[name, key]:.2f} FPS",
                            22,
                            "white",
                            "ra",
                        )
                for tick in range(len(keys)):
                    for i, g in enumerate(machines):
                        refresh = next(loops[i])
                        assert refresh == tick + 1
                        image.paste(
                            g.screen.image.convert("RGB").resize(
                                (480, 432), Image.Resampling.NEAREST
                            ),
                            (16 + 496 * i, 102),
                        )
                    d.line(
                        (16, 542, 16 + (tick + 1) * (size[0] - 32) // len(keys), 542),
                        fill=TEAL,
                        width=3,
                    )
                    enc.stdin.write(image.tobytes())
                if key == "open":
                    assert all(g.memory[0xC521] > 0 for g in machines)
                print(key, len(keys), flush=True)
            finally:
                for g in machines:
                    g.stop(save=False)
    assert enc.returncode == 0


if __name__ == "__main__":
    compare()
    movie()
