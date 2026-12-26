"""Capture current and previous cartridge LCDs against the previous desktop renderer.

Run from Cartridge using the finish/run.sh PYTHONPATH. The E1M1 spawn and
oblique spawn are additional illustrations, outside the 123-view score.
Only the desktop column uses host assistance. The optional --symbols path
checks that the candidate reaches its live foreground pass on each pose.
"""

import argparse
import csv
import hashlib
import re
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from capture90 import (
    WAD,
    Camera,
    Mission,
    Wad,
    LiveHangar,
    VIEW_SHARED,
    position,
    shots,
)
from compare_fast_views import font
from score import difference, surfaces, scores as per_frame, pair
import studio

BASE = Path("build/shared-v90/lanes/lanes.gbc")
OUT = BASE.parent.parent / "finish"
LANDMARKS = (
    "Spawn",
    "Spawn facing back",
    "Stairs",
    "Upper landing",
    "Walkway",
    "Closed door",
    "Open door",
    "Computer room",
    "Spawn at an angle",
)


def cameras(data, level, cases):
    b, j = level.spawn
    spawn = struct.unpack_from("<HHB", data, b * 16384 + j)
    assert spawn == (1856, 1616, 192)
    yield "spawn", spawn, (), None
    for i, s in enumerate(cases):
        x, y, yaw, sector, _, eye, _ = s.camera
        yield s.name, (x - level.ox, level.oy - y, yaw), s.opened, (sector, eye)
        if i == 6:
            yield "oblique", (spawn[0], spawn[1], spawn[2] + 20), (), None


def capture(rom, cases, *, desktop=False, actors=False, symbols=None):
    data = rom.read_bytes()
    mission = Mission(data, Wad(WAD), 1)
    c = Camera(data, mission, 1, sound=False, readiness_refreshes=900)
    g = c.gb
    frames = {}
    poses = {}
    live = None
    try:
        if desktop:
            # The caller supplies the frozen reference build.
            # Keep the host compiler's shared library local to this run.
            OUT.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=OUT) as d, patch.object(studio, "D", Path(d)):
                live = LiveHangar(rom, WAD, Path(str(rom) + ".debug/symbols.noi"))
            live.attach(g)
        seen = []
        if symbols:
            assert not desktop
            addr = re.search(
                r"^DEF _project_masked_faces (0x[0-9a-fA-F]+)$",
                symbols.read_text(),
                re.M,
            )
            assert addr, "Expected matching source symbols for the candidate"
            bank, pc = divmod(int(addr[1], 16), 65536)
            g.hook_register(bank, pc, lambda _: seen.append(True), None)
        for name, pose, opened, expected in cameras(data, mission, cases):
            seen.clear()
            c.view(
                *pose,
                VIEW_SHARED,
                hidden=() if actors else range(mission.objects),
                opened=opened,
            )
            g.tick(6, True)
            m = g.memory
            if not actors:
                m[0xFF40] &= ~2
                g.tick(1, True)
            if symbols:
                assert seen, f"Live foreground pass missing at {name}"
            if live and live.error:
                raise live.error
            eye = ((m[0xC2D9] + 128) % 256 - 128) * 8 + 41
            assert m[0xC2FF] == VIEW_SHARED and (*position(g), m[0xC197]) == pose
            if expected is not None:
                assert (m[0xC1AF], eye) == expected
            poses[name] = (*pose, m[0xC1AF], eye)
            frames[name] = g.screen.ndarray[: 144 if actors else 112, :, :3].copy()
        if live:
            assert live.draws >= len(frames)
    finally:
        g.stop(save=False)
    return frames, poses


def sheet(sets, filename, scale=3, labels=LANDMARKS):
    dx = 160 * scale
    dy = next(iter(sets[0][1].values())).shape[0] * scale
    names = list(sets[0][1])[: len(labels)]
    panel = Image.new(
        "RGB", (36 + (dx + 12) * len(sets), 76 + (dy + 39) * len(names)), "#10161b"
    )
    draw = ImageDraw.Draw(panel)
    for j, ((header, frames), color) in enumerate(
        zip(sets, ("#efbd88", "#89e7bf", "#c6d8ee", "#efefee"))
    ):
        left = 24 + (dx + 12) * j
        draw.text(
            (left, 14),
            header,
            fill="#c6d8ee" if j == len(sets) - 1 else color,
            font=font(26),
        )
        draw.rectangle(
            (left, 53, left + dx - 1, 55),
            fill="#c6d8ee" if j == len(sets) - 1 else color,
        )
        for i, (key, label) in enumerate(zip(names, labels, strict=True)):
            y = 68 + i * (dy + 39)
            if not j:
                draw.text((left, y), label, fill="#dae7f1", font=font(20))
            panel.paste(
                Image.fromarray(frames[key]).resize((dx, dy), Image.Resampling.NEAREST),
                (left, y + 29),
            )
    panel.save(filename)


def scores(rows, reference, actual, tag):
    a = np.stack([actual[s.name] for s in rows])
    r = np.stack([reference[s.name] for s in rows])
    # Use the same boundary mask as lanes for both reference targets.
    edges = np.stack([dict(surfaces(s.labels))["boundary"] for s in rows])
    diff = difference(a, r)
    close = diff <= 2
    return dict(
        build=tag,
        views=len(rows),
        agreement=round(100 * float(close.mean()), 4),
        exact=round(100 * float((diff == 0).mean()), 4),
        boundary=round(100 * float(close[edges].mean()), 4),
        mae=round(float(np.abs(a.astype("i2") - r).mean()), 4),
        pass50=int((close.mean((1, 2)) >= 0.5).sum()),
    )


def run(candidate=None, out=OUT, actors=False, symbols=None):
    if symbols and candidate is None:
        raise ValueError("--symbols needs a candidate ROM")
    out.mkdir(parents=True, exist_ok=True)
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    if actors:
        cases = cases[:7]
    builds = [("Before", BASE)]
    game = (
        {s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases}
        if not actors
        else {}
    )
    if candidate:
        builds.append(("After", candidate))
    sets = []
    reference, poses = capture(BASE, cases, desktop=True, actors=actors)
    report = []
    detail = []
    scored = {s.name for s in cases}
    for label, path in builds:
        images, other = capture(
            path, cases, actors=actors, symbols=symbols if label == "After" else None
        )
        assert poses == other
        sets.append((label, images))
        if not actors:
            row = scores(cases, reference, images, label)
            game_scores = scores(cases, game, images, label)
            for metric in ("agreement", "exact", "boundary", "mae", "pass50"):
                row["pc_" + metric] = game_scores[metric]
            row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            print(row, flush=True)
            report.append(row)
            for key, actual in images.items():
                values = per_frame(reference[key], actual)
                detail.append(
                    dict(
                        build=label,
                        view=key,
                        scored=int(key in scored),
                        agreement=round(values["match_pct"], 4),
                        exact=round(values["exact555_pct"], 4),
                        mae=round(float(values["mae"]), 4),
                    )
                )
    sets.append(("Desktop", reference))
    name = "actors" if actors else "matched"
    sheet(sets, out / (name + ".png"))
    sheet(sets, out / (name + "-small.png"), 2)
    if report:
        quartet = [
            (label, {s.name: frames[s.name] for s in cases[:7]})
            for label, frames in sets
        ]
        quartet.append(("PC  /  4 × 4", game))
        sheet(quartet, out / "four.png", 2, labels=LANDMARKS[1:8])
        for filename, rows in (("desktop.csv", report), ("desktop-views.csv", detail)):
            with (out / filename).open("w", newline="") as fp:
                w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
    print(out / (name + ".png"), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate", nargs="?", type=Path)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--actors", action="store_true")
    p.add_argument("--symbols", type=Path)
    run(**vars(p.parse_args()))
