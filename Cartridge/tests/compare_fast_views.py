"""Compare two playable cartridges against local PC captures at the same camera poses."""

import argparse
import csv
import hashlib
import math
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from test_episode_consistency import Camera, Mission, Wad, position
from test_source_bsp_render import CASES
from benchmark_combat import encounter, measure
from view_modes import SHARED

STARTS = Path(__file__).parent / "fixtures/pc-mission-starts.npz"
NAMES = {
    "entrance": "Entrance lights",
    "stairs-bottom": "Stairs from below",
    "stairs-top": "Upper landing",
    "toxic-walkway": "Toxic walkway",
    "door-closed": "Shutter closed",
    "door-open": "Shutter open",
    "computer": "Computer room",
}


def captures(data, wad, rooms, mode=5):
    frames = {}
    for n in range(1, 10):
        level = Mission(data, wad, n)
        bank, offset = level.spawn
        spawn = struct.unpack_from("<HHB", data, 16384 * bank + offset)
        views = [(f"E1M{n}", *spawn, (), ())]
        if n == 1 and rooms:
            for name, x, y, angle, opened in CASES:
                views.append(
                    (
                        name,
                        x - level.ox,
                        level.oy - y,
                        angle,
                        opened,
                        range(len(level.actors)),
                    )
                )
        cam = Camera(data, level, n, sound=False, readiness_refreshes=900)
        try:
            for name, x, y, angle, opened, hidden in views:
                gb = cam.view(x, y, angle, mode, hidden=hidden, opened=opened)
                gb.tick(6, True)
                assert (position(gb), gb.memory[0xC197], gb.memory[0xC2FF]) == (
                    (x, y),
                    angle,
                    mode,
                )
                frames[name] = gb.screen.image.convert("RGB").crop((0, 0, 160, 112))
        finally:
            cam.gb.stop(save=False)
    return frames


def references(directory):
    result = {}
    with np.load(STARTS) as levels:
        for n, frame in enumerate(levels["rgb"], 1):
            result[f"E1M{n}"] = Image.fromarray(frame[:168]).resize(
                (160, 112), Image.Resampling.BOX
            )
    if directory is not None:
        poses = json.loads((directory / "report.json").read_text())["cases"]
        for name, x, y, angle, opened in CASES:
            case = next(c for c in poses if c["case"] == name)
            assert case["camera"] == [x, y, angle]
            assert bool(opened) == bool(case["sector_height_changes"])
            with Image.open(directory / f"{name}-pc-native.png") as image:
                assert image.size == (160, 112)
                result[name] = image.convert("RGB")
    return result


def errors(ref, img):
    delta = np.asarray(img, float) - np.asarray(ref, float)
    tile = delta.reshape(14, 8, 20, 8, 3).mean((1, 3))
    return round(float(abs(delta).mean()), 3), round(float(abs(tile).mean()), 3)


def font(size):
    for path in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def sheet(dst, frames, names, labels, scale=2):
    w, h = 160 * scale, 112 * scale
    step = h + 55
    panel = Image.new("RGB", (3 * w + 80, 76 + step * len(names)), "#111724")
    draw = ImageDraw.Draw(panel)
    for i, label in enumerate(("PC reference", *labels)):
        left = 20 + i * (w + 20)
        draw.text(
            (left, 16), label, font=font(24), fill="#68e1cc" if i == 2 else "#f0f4ff"
        )
        for j, key in enumerate(names):
            top = 52 + step * j
            if not i:
                draw.text(
                    (left, top + 5), NAMES.get(key, key), font=font(19), fill="#b2c2da"
                )
            panel.paste(
                frames[i][key].resize((w, h), Image.Resampling.NEAREST),
                (left, top + 32),
            )
    panel.save(dst)


def benchmark(data, wad, destination, mode=5):
    """Identical controller routes in the closest encounter on each map."""
    rows = []
    for n in range(1, 10):
        m = Mission(data, wad, n)
        i, _, x, y, _ = encounter(m)
        tx, ty = m.actors[i][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        for route in ("right+a", "left+a", "up+a", "up+right", "down+left"):
            camera = Camera(data, m, n, sound=False, readiness_refreshes=900)
            try:
                gb = camera.view(x, y, yaw, mode)
                result = measure(gb, route.split("+"), 300)
                assert result["overflow"] == 0
                rows.append(dict(mission=n, route=route, **result))
            finally:
                camera.gb.stop(save=False)
    with destination.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    rates = [r["LCD_fps"] for r in rows]
    print(
        f"{destination}   {np.mean(rates):.3f} visible updates/s, lowest average {min(rates):.3f}"
    )


def main(args):
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    wad = Wad(args.wad)
    pc = references(args.rooms)
    modes = {0: "Textured", 5: "Fast Play", 7: "Textured Play", SHARED: "Shared Tiles"}
    labels = [f"{modes[m]}   /   {v}" for m, v in zip(args.modes, args.labels)]
    frames = [pc]
    for path, mode in zip((args.before, args.after), args.modes):
        data = path.read_bytes()
        print(path, hashlib.sha256(data).hexdigest())
        frames.append(captures(data, wad, args.rooms is not None, mode))
        if args.benchmark:
            benchmark(
                data,
                wad,
                out / ("before.csv" if len(frames) == 2 else "after.csv"),
                mode,
            )
    with (out / "views.csv").open("w", newline="") as stream:
        csvout = csv.writer(stream)
        csvout.writerow(
            ["view", "before_rgb", "before_tile", "after_rgb", "after_tile"]
        )
        values = []
        for name, ref in pc.items():
            row = [n for run in frames[1:] for n in errors(ref, run[name])]
            csvout.writerow([name, *row])
            values.append(row)
        print("Mean errors", np.mean(values, axis=0))
    sheet(out / "episode.png", frames, [f"E1M{i}" for i in range(1, 10)], labels)
    if args.rooms is not None:
        sheet(out / "hangar.png", frames, ["E1M1", *NAMES], labels)
        sheet(
            out / "highlights.png",
            frames,
            ["door-closed", "E1M7", "E1M8", "computer", "toxic-walkway", "stairs-top"],
            labels,
            3,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("before", "after", "wad", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument(
        "--rooms",
        type=Path,
        help="Local directory of room captures and camera manifest",
    )
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Run five movement and firing routes per map",
    )
    parser.add_argument(
        "--labels", nargs=2, default=("Before", "After"), metavar=("BEFORE", "AFTER")
    )
    parser.add_argument(
        "--modes",
        nargs=2,
        type=int,
        choices=(0, 5, 7, SHARED),
        default=(5, 5),
        help="Compare Textured (0), Fast Play (5), Textured Play (7) or Shared Tiles (9)",
    )
    main(parser.parse_args())
