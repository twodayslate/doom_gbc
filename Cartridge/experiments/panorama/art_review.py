"""Use project PC captures as read-only comparison targets."""

import sys
import json
from PIL import Image, ImageDraw
import numpy as np
from measure import OUT, m, rom, position, Camera
from geometry import ROOT
from show import font, bg, ink, mute, accent
from evidence import record


def captures(tag):
    poses = [
        (1856, 1616, 192),
        (1856, 1616, 64),
        (1856, 1464, 192),
        (1840, 1184, 128),
        (1856, 1616, 212),
    ]
    cam = Camera(rom(tag), m, 1, sound=True, readiness_refreshes=900)
    scenes = []
    try:
        for x, y, yaw in poses:
            g = cam.view(x, y, yaw, 5)
            g.tick(8, True)
            assert position(g) == (x, y) and g.memory[0xC197] == yaw
            scene = g.screen.image.crop((0, 0, 160, 112)).convert("RGB")
            scenes.append(scene)
    finally:
        cam.gb.stop(save=False)
    return scenes


def reference():
    starts = np.load(ROOT / "tests/fixtures/pc-mission-starts.npz")["rgb"]
    yield Image.fromarray(starts[0, :168]).resize((160, 112), Image.Resampling.BOX)
    rear = ROOT / "build/source-bsp/pc-reference/entrance-pc-native.png"
    if rear.exists():
        assert (rear.parent / "cameras").read_text().splitlines()[0].split()[:3] == [
            "1056",
            "-3616",
            "64",
        ]
        with Image.open(rear) as ref:
            assert ref.size == (160, 112)
            yield ref.convert("RGB")


def metrics(ref, scene):
    # Identical aperture for every capture. Include the weapon and all actors.
    a = np.array(ref, dtype=float)
    b = np.array(scene, dtype=float)

    def means(t):
        return t.reshape(14, 8, 20, 8, 3).mean(axis=(1, 3))

    return dict(
        rgb_mae=round(float(np.abs(a - b).mean()), 2),
        tile_rgb_mae=round(float(np.abs(means(a) - means(b)).mean()), 2),
    )


def sheet():
    before = captures("trim")
    after = captures("shaded")
    pc = list(reference())
    scores = {}
    panel = Image.new("RGB", (1512, 126 + len(pc) * 380), bg)
    d = ImageDraw.Draw(panel)
    d.text((24, 15), "Entry hall    /    Matching views", font=font(32, True), fill=ink)
    d.text(
        (1488, 24), "160 × 112 viewport     /     3× scale", font=font(21), fill=mute, anchor="ra"
    )
    for j, label in enumerate(["PC reference", "Previous panorama", "Revised panorama"]):
        d.text((24 + 492 * j, 70), label, font=font(24, True), fill=accent if j == 2 else ink)
    for i, ref in enumerate(pc):
        title = ["Facing the pool", "Facing the entrance door"][i]
        scores[title] = {}
        for j, (tag, shot) in enumerate([("pc", ref), ("trim", before[i]), ("shaded", after[i])]):
            panel.paste(shot.resize((480, 336), 0), (24 + 492 * j, 112 + i * 380))
            if j:
                scores[title][tag] = metrics(ref, shot)
        d.text((24, 454 + i * 380), title, font=font(18), fill=mute)
    panel.save(OUT / "art-comparison.png")
    print(json.dumps(scores, indent=2), flush=True)
    (OUT / "art-metrics.json").write_text(json.dumps(scores, indent=2) + "\n")
    panel = Image.new("RGB", (1020, 1244), bg)
    d = ImageDraw.Draw(panel)
    for j, col in enumerate((before, after)):
        x = 24 + 492 * j
        d.text(
            (x, 22),
            ["Previous panorama", "Revised panorama"][j],
            font=font(27, True),
            fill=accent if j else ink,
        )
        for i, shot in enumerate(col[2:]):
            panel.paste(shot.resize((480, 336), 0), (x, 72 + 384 * i))
            d.text(
                (x, 416 + 384 * i),
                ["Approach", "View across the pool", "Turn toward the exit"][i],
                font=font(18),
                fill=mute,
            )
    panel.save(OUT / "art-angles.png")


if __name__ == "__main__":
    sheet()
    if "--movie" in sys.argv:
        record(("trim", "shaded"), ("Previous panorama", "Revised panorama"), "art-")
