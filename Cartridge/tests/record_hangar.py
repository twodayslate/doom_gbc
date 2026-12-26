"""Capture the complete v89 Textured Play route from power-on. Requires PyBoy 2.7.0 and FFmpeg."""

import argparse
import hashlib
import io
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import numpy as np
from pyboy import PyBoy

SHA256 = "a2b8125fde3ea1fc1e5fd82d167cd614f004b89005c9aa6ce8ea40b1c24cef14"
RATE = 262144 / 4389
KEYS = dict(u="up", d="down", l="left", r="right", a="a", b="b")
# Complete held sets followed by refresh counts. Bare numbers release every key.
# Separate turns and walks retain the original controller timings.
ROUTE = [
    ("Hangar", "32 u78 26"),
    ("Stairs and armor", "l49 20 u190 16 u75 32 r92 20 u262 15"),
    ("First door", "l32 10 u90 l21 9 u74 10 r46 14 u44 20 b7 27"),
    (
        "Computer room",
        "u104 15 l6 10 ua21 a28 la16 a61 14 u26 16 d38 5 r62 9 u40 6 l49 10 u107 12",
    ),
    ("Corridor ambush", "u38 10 r31 10 a49 20 u61 10 r21 10 u27 15"),
    (
        "Zigzag and ledge",
        "28 r17 8 u44 18 l21 16 l27 17 u34 18 a90 10 r36 16 a60 17 l33 9 u27 4 r50 9 u64 18",
    ),
    ("Secret door", "l21 10 u47 15 r49 7 u15 b7 33 u60 12 l17 8 u83 10 r19 8 u37 13"),
    ("Courtyard armor", "u35 r47 14 u80 22 l27 12 u95 15 d94 l70 10 u84 9 l48 10"),
    (
        "Lowering the ledge",
        "u58 4 l20 5 u69 12 r21 6 u39 14 b8 23 u29 8 r48 6 u40 11 b8 36 u32 15 u23 10 d144 10",
    ),
    ("Hidden shotgun", "l52 10 u94 10 r52 9 u66 12 r37 7 u47 74"),
    (
        "Return to the lift trigger",
        "r79 10 u48 l21 4 u65 12 l26 4 u114 9 u22 10 u45 l32 4 u48 15 l86 18",
    ),
    (
        "Timed lift and upper passage",
        "u46 ur28 u62 u80 u49 ur19 u55 ul25 u14 17 l27 6 u20 l47 6 u105 10 r24 5 u26 l39 5 u65 6 l40 8 u55 15",
    ),
    (
        "Last fight",
        "l24 8 u130 8 l24 6 u100 15 b9 26 l13 10 a58 23 r18 14 u28 12 r12 10 a8 46",
    ),
    ("Exit switch", "20 l14 12 u102 13 b7 43 u28 17 r47 12 u9 26 b7 24"),
    ("Results", "730"),
]


def capture(rom, folder, *, setup=None):
    data = rom.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHA256, (
        "This input recording requires the exact v89 cartridge"
    )
    gb = PyBoy(
        io.BytesIO(data),
        window="null",
        cgb=True,
        sound_emulated=True,
        sound_volume=100,
        sound_sample_rate=48000,
    )
    gb.set_emulation_speed(0)
    r = gb.memory
    markers = []
    frames = 0
    dead = set()
    armor = False
    shotgun = False
    last = None
    updates = active = 0

    def word(addr):
        return r[addr] | (r[addr + 1] << 8)

    with (
        (folder / "lcd.rgb").open("wb") as lcd,
        (folder / "sfx.f32").open("wb") as audio,
    ):

        def tick():
            nonlocal frames, last, active, updates, armor, shotgun
            gb.tick(1, True)
            # The first complete Hangar LCD refresh is number 45 after Start.
            if frames < 0:
                frames += 1
                return
            assert r[0xFF25] == 0x44
            image = gb.screen.ndarray[:, :, :3]
            lcd.write(image.tobytes())
            samples = gb.sound.ndarray[:, 0].astype(np.float32) / 16
            audio.write(samples.tobytes())
            assert r[0xC196] == 0 and r[0xC1A4] in (1, 5) and r[0xC19B] > 0
            if r[0xC1A4] == 1:
                picture = image[:112].tobytes()
                updates += last is not None and last != picture
                active += 1
                last = picture
                armor |= word(0xC182) < 620 and r[0xC19C] == 100
                shotgun |= r[0xC198] == 2 and r[0xC19E] > 0
                for i in (52, 53, 3, 2, 4, 6):
                    if not r[4, 0xD005 + 6 * i] and i not in dead:
                        print(f"Enemy {i} at {frames / RATE:.2f}s")
                        dead.add(i)
            frames += 1

        try:
            if setup is not None:
                setup(gb)
            gb.tick(240, True)
            gb.button("b", delay=9)
            gb.tick(45, True)
            assert r[0xC2FF] == 7
            # Output routing only. PCM effects play on channel 3. Neither pulse
            # channel is sent to the recording. No gameplay state changes.
            r[0xFF25] = 0x44
            gb.button("start", delay=9)
            frames = -44
            for _ in range(249):
                tick()
            assert word(0xC18E) == 6 and not dead
            held = set()
            for title, sequence in ROUTE:
                markers.append((frames if markers else 0, title))
                for command in sequence.split():
                    keys, duration = re.fullmatch(
                        r"([udlrab]*)([0-9]+)", command
                    ).groups()
                    new = set(keys)
                    for key in sorted(held - new):
                        gb.button_release(KEYS[key])
                    for key in sorted(new - held):
                        gb.button_press(KEYS[key])
                    held = new
                    for _ in range(int(duration)):
                        tick()
            tally = struct.unpack("<5H", bytes(r[0xCDF8:0xCE02]))
            print(
                "Final tally",
                tally,
                "refreshes",
                frames,
                "active",
                active,
                "view changes",
                updates,
            )
            assert (
                armor and shotgun and len(dead) == word(0xC18C) == 6 and r[0xCDF1] == 3
            )
            assert r[0xC1A4] == 5 and r[0xCDF2] == 4 and tally[:3] == (100, 29, 100)
        finally:
            gb.stop(save=False)
    return frames, markers


def encode(folder, output, frames, markers, *, label="GBC Textured Play v89"):
    # Convert the emulator's sample clock to the actual duration of the LCD run.
    sample_count = (folder / "sfx.f32").stat().st_size // 4
    sr = round(sample_count * RATE / frames)
    meta = folder / "chapters.txt"
    with meta.open("w") as f:
        print(f";FFMETADATA1\ntitle=Hangar | {label}", file=f)
        for (start, name), (end, _) in zip(markers, markers[1:] + [(frames, None)]):
            print(
                f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(start * 1000 / RATE)}\nEND={round(end * 1000 / RATE)}\ntitle={name}",
                file=f,
            )
    temp = folder / "run.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            "160x144",
            "-framerate",
            "262144/4389",
            "-i",
            str(folder / "lcd.rgb"),
            "-f",
            "f32le",
            "-ar",
            str(sr),
            "-ac",
            "1",
            "-i",
            str(folder / "sfx.f32"),
            "-f",
            "ffmetadata",
            "-i",
            str(meta),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map_metadata",
            "2",
            "-map_chapters",
            "2",
            "-vf",
            "scale=960:864:flags=neighbor:out_color_matrix=bt709",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "12",
            "-g",
            "120",
            "-af",
            "highpass=f=45,aresample=48000,alimiter=limit=0.90:level=false:latency=true",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(temp),
        ],
        check=True,
    )
    temp.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".mp4":
        parser.error("Use an MP4 output file")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        folder = Path(tmp)
        frames, markers = capture(args.rom, folder)
        encode(folder, args.output, frames, markers)
