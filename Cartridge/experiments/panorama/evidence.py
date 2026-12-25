"""Capture frames at identical poses, and whole input trials in real time."""

import csv
import subprocess
from measure import OUT, init, m, rom, steps, trials, HZ, position, Camera
from show import font, bg, ink, mute, accent
from PIL import Image, ImageDraw


def compare():
    poses = [(1856, 1616, 192), (1856, 1464, 192), (1840, 1184, 128)]
    panel = Image.new("RGB", (1512, 1162), bg)
    d = ImageDraw.Draw(panel)
    d.text(
        (24, 16),
        "Entry hall    /    Three matching camera positions",
        font=font(30, True),
        fill=ink,
    )
    d.text((1488, 22), "160 × 112 viewport    /    3× scale", font=font(21), anchor="ra", fill=mute)
    for j, (tag, label) in enumerate(
        [
            ("v84", "v84    /    Release"),
            ("lit", "Trial    /    Diagonal seams"),
            ("trim", "Final trial    /    Subtle floor"),
        ]
    ):
        cam = Camera(rom(tag), m, 1, sound=True, readiness_refreshes=900)
        x = 24 + 492 * j
        d.text((x, 76), label, font=font(23, True), fill=accent if j == 2 else ink)
        try:
            for i, (px, py, yaw) in enumerate(poses):
                g = cam.view(px, py, yaw, 5)
                g.tick(8, True)
                assert position(g) == (px, py) and g.memory[0xC197] == yaw, (
                    position(g),
                    g.memory[0xC197],
                )
                scene = g.screen.image.crop((0, 0, 160, 112))
                panel.paste(scene.resize((480, 336), 0), (x, 114 + i * 344))
        finally:
            cam.gb.stop(save=False)
    panel.save(OUT / "comparison.png")


def record(tags=("v84", "trim"), labels=("v84", "Panorama"), name_prefix=""):
    names = [
        ("forward", "Straight ahead"),
        ("offset", "Off-center walk"),
        ("curve", "Walking turn"),
        ("water", "Turn inside the pool"),
        ("fight", "Turn and fire   /   Two staged soldiers"),
        ("attack", "Advance and fire   /   Two staged soldiers"),
    ]
    rates = {
        tag: {r["test"]: r for r in csv.DictReader((OUT / f"{tag}.csv").open())} for tag in tags
    }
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
        "1328x688",
        "-framerate",
        "4194304/70224",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "veryfast",
        "-crf",
        "12",
        "-movflags",
        "+faststart",
        str(OUT / (name_prefix + "comparison.mp4")),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
        try:
            for i, (name, label) in enumerate(names, 1):
                games = [init(tag, name) for tag in tags]
                panel = Image.new("RGB", (1328, 688), bg)
                d = ImageDraw.Draw(panel)
                d.text((16, 11), f"0{i}    /    {label}", font=font(29, True), fill=ink)
                d.text(
                    (1312, 15),
                    trials[name][3].replace("+", " + ").upper(),
                    anchor="ra",
                    font=font(22, True),
                    fill=mute,
                )
                pages = [g.memory[0xFF40] & 8 for g, _ in games]
                flips = [0, 0]
                for j, tag in enumerate(tags):
                    x = 16 + 656 * j
                    d.text((x, 56), labels[j], font=font(24, True), fill=[ink, accent][j])
                    d.text(
                        (x + 640, 56),
                        f"{rates[tag][name]['background']} background updates/s",
                        anchor="ra",
                        font=font(23),
                        fill=mute,
                    )
                try:
                    for a, b in zip(*(steps(g, keys) for g, keys in games)):
                        assert a == b
                        for j, (g, _) in enumerate(games):
                            p = g.memory[0xFF40] & 8
                            flips[j] += p != pages[j]
                            pages[j] = p
                            panel.paste(
                                g.screen.image.convert("RGB").resize((640, 576), 0),
                                (16 + j * 656, 96),
                            )
                        if a == 30:
                            panel.save(OUT / f"{name_prefix}cut{i}.png")
                        enc.stdin.write(panel.tobytes())
                    assert a == trials[name][4]
                    for j, tag in enumerate(tags):
                        assert round(flips[j] * HZ / a, 2) == float(rates[tag][name]["pages"])
                    print(name, a, flips, flush=True)
                finally:
                    for g, _ in games:
                        g.stop(save=False)
        finally:
            enc.stdin.close()
        assert enc.wait() == 0


if __name__ == "__main__":
    compare()
    record()
