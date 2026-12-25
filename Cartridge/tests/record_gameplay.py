"""Capture a continuous Fast Play run from an existing GBC cartridge using only gamepad input."""

import argparse
import io
from pathlib import Path
import subprocess
from pyboy import PyBoy

# Opening route from experiments/scene-tiles/bench.py. Durations are LCD refreshes.
ROUTE = [
    ("up", 78),
    ("", 30),
    ("right", 48),
    ("", 30),
    ("up", 80),
    ("", 32),
    ("left", 48),
    ("", 32),
    ("up", 155),
    ("", 32),
    ("right", 48),
    ("", 36),
    ("up", 44),
    ("", 32),
    ("b", 7),
    ("", 47),
    ("up+a", 95),
    ("a", 90),
    ("", 40),
    ("left+a", 15),
    ("a", 145),
    ("", 45),
]


def record(rom, output, extra_burst, projected=False):
    route = ROUTE + ([("a", 50), ("", 32)] if extra_burst else []) + [("up", 39), ("", 47)]
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(".partial.mp4")
    command = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgba",
        "-video_size",
        "160x144",
        "-framerate",
        "262144/4389",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=960:864:flags=neighbor",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "13",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(temp),
    ]
    gb = PyBoy(io.BytesIO(rom.read_bytes()), window="null", sound_emulated=False, cgb=True)
    try:
        gb.set_emulation_speed(0)
        gb.tick(240, True)
        if projected:
            gb.button("b", delay=9)
            gb.tick(45, True)
            assert gb.memory[0xC2FF] == 7
        gb.button("start", delay=9)
        gb.tick(249, True)
        held = set()
        shots = 0
        ammo = gb.memory[0xC19D]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
            for buttons, duration in route:
                new = set(buttons.split("+")) if buttons else set()
                for key in sorted(held - new):
                    gb.button_release(key)
                for key in sorted(new - held):
                    gb.button_press(key)
                held = new
                for _ in range(duration):
                    gb.tick(1, True)
                    assert gb.memory[0xC1A4] == 1 and gb.memory[0xC19B] > 0
                    shots += max(0, ammo - gb.memory[0xC19D])
                    ammo = gb.memory[0xC19D]
                    video.stdin.write(gb.screen.ndarray.tobytes())
        if video.returncode:
            raise RuntimeError(f"FFmpeg exited with {video.returncode}")
        assert shots >= 15
        temp.replace(output)
        print(output, sum(n for _, n in route), "frames,", shots, "shots,", gb.memory[0xC19B], "HP")
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--extra-burst", action="store_true", help="Fire again before advancing")
    parser.add_argument("--projected", action="store_true", help="Select Textured Play on the title screen")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".mp4":
        parser.error("Output must be an MP4 file")
    record(args.rom, args.output, args.extra_burst, args.projected)
