"""Capture real-time LCD output from two independently running ROMs."""

import csv
import subprocess
from PIL import Image, ImageDraw
from compare_fast_views import font
from benchmark_combat import REFRESH_HZ
from matrix import OUT, VIEW_SHARED, shots, camera


def record(tag, route, keys, frames, *, rom=None):
    run = camera((rom or OUT / (tag + ".gbc")).read_bytes())
    try:
        x, y, yaw = 1856, 1616, 192
        if route == "offset":
            y -= 32
        if route in ("fight", "zigzag", "climb"):
            idx = {"fight": 6, "zigzag": 3, "climb": 1}[route]
            shot = [s for s in shots()[0] if s.background][idx]
            x, y, yaw = shot.camera[:3]
            x, y = x - run.m.ox, run.m.oy - y
        gb = run.view(x, y, yaw, VIEW_SHARED)
        page = gb.memory[0xFF40] & 8
        seen = 0
        for key in keys:
            gb.button_press(key)
        pictures = []
        for _ in range(frames):
            gb.tick(1, True)
            now = gb.memory[0xFF40] & 8
            seen += now != page
            page = now
            pictures.append(gb.screen.image.convert("RGB").copy())
        return pictures, round(seen * REFRESH_HZ / frames, 3)
    finally:
        run.gb.stop(save=False)


def movie():
    tags = ["stock", "P"]
    runs = {}
    for filename in ["controller", "paired_controller", "offset"]:
        with (OUT / (filename + ".csv")).open() as f:
            for row in csv.DictReader(f):
                if filename == "offset" and row["keys"] != "right+a":
                    continue
                runs[(row["trial"], row.get("route", "offset"))] = float(
                    row["world_fps"]
                )
    process = subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "1344x748",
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
            "15",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(OUT / "turn-and-fight.mp4"),
        ],
        stdin=subprocess.PIPE,
    )
    try:
        for part, (title, route, keys, duration) in enumerate(
            [
                ("Starting turn and fire", "fire", ["right", "a"], 300),
                ("Same turn, 32 units forward", "offset", ["right", "a"], 300),
                ("Walk from spawn", "early", ["up"], 120),
                ("Computer room fight", "fight", ["right", "a"], 300),
            ],
            1,
        ):
            plate = Image.new("RGB", (1344, 748), "#101417")
            draw = ImageDraw.Draw(plate)
            draw.text(
                (24, 14), f"{part} / 4     {title}", font=font(31), fill="#f4f6f7"
            )
            draw.text(
                (1320, 20),
                "HANGAR    /    PYBOY    /    REAL TIME",
                font=font(18),
                fill="#b4bfc4",
                anchor="ra",
            )
            pair = []
            for j, tag in enumerate(tags):
                frames, fps = record(tag, route, keys, duration)
                assert fps == runs[tag, route], (tag, route, fps)
                pair.append(frames)
                col = "#e2e4ea" if j == 0 else "#7ce0cd"
                x = 24 + 656 * j
                draw.text(
                    (x, 69),
                    ["Current cartridge", "Paired caches"][j],
                    font=font(24),
                    fill=col,
                )
                draw.text(
                    (x + 640, 69),
                    f"{fps:.2f} world FPS",
                    font=font(24),
                    anchor="ra",
                    fill=col,
                )
                draw.rectangle((x, 105, x + 639, 107), fill=col)
            draw.text(
                (24, 704),
                "Identical held inputs   /   Independent game timing   /   No frame interpolation",
                font=font(20),
                fill="#bbc8cf",
            )
            for q in range(duration):
                for j in range(2):
                    plate.paste(
                        pair[j][q].resize((640, 576), Image.Resampling.NEAREST),
                        (24 + 656 * j, 114),
                    )
                process.stdin.write(plate.tobytes())
            print(route, duration, flush=True)
    finally:
        process.stdin.close()
        assert process.wait() == 0


if __name__ == "__main__":
    movie()
