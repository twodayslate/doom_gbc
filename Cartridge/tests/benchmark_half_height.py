"""Compare full gameplay in the two renderer builds at matched E1M1 cameras."""
import argparse
import csv
from pathlib import Path

import numpy as np

from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad, approaches, encounter

REFRESHES = 360


def cameras(m):
    computer = (2131 - m.ox, m.oy + 2518, 220)
    yield "Computer room", computer, ("right",)
    yield "Computer room", computer, ("left",)
    yield "Computer room", computer, ("right", "a")
    yield "Entrance", (1056 - m.ox, m.oy + 3616, 64), ("right",)
    _, _, x, y, yaw = encounter(m)
    yield "Two enemies", (x, y, yaw), ("a",)
    door = next(record for record in m.records if record[4] == 1)
    yield "Hangar door", next(approaches(m, door)), ("b", "up")


def trial(rom, wad, mode):
    data = rom.read_bytes()
    level = Mission(data, wad, 1)
    for scene, pose, buttons in cameras(level):
        camera = Camera(data, level, 1, sound=True)
        try:
            gb = camera.view(*pose, mode)
            gb.tick(90, True, True)
            assert gb.memory[0xc2fe] == 0 and gb.memory[0xff40] & 2
            assert int.from_bytes(gb.memory[0xc102:0xc104], "little") > 0
            last_image = gb.screen.ndarray[:112].tobytes()
            page = gb.memory[0xff40] & 8
            changes = pages = gap = last = audio_peak = 0
            start_ammo = gb.memory[0xc19d]
            for button in buttons:
                gb.button_press(button)
            for frame in range(1, REFRESHES + 1):
                gb.tick(1, True, True)
                assert gb.memory[0xc1a4] == 1, (scene, "left gameplay", frame)
                image = gb.screen.ndarray[:112].tobytes()
                if image != last_image:
                    changes += 1
                    gap = max(gap, frame-last)
                    last = frame
                    last_image = image
                current = gb.memory[0xff40] & 8
                pages += current != page
                page = current
                audio_peak = max(audio_peak, int(np.ptp(gb.sound.ndarray.astype(np.int16))))
            shots = start_ammo - gb.memory[0xc19d]
            assert audio_peak and ("a" not in buttons or shots > 0), (scene, shots, audio_peak)
            yield (scene, "+".join(buttons), REFRESHES, changes, pages,
                   round(changes*REFRESH_HZ/REFRESHES, 2), round(pages*REFRESH_HZ/REFRESHES, 2),
                   max(gap, REFRESHES-last), shots, audio_peak)
        finally:
            camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate-label", default="half-height")
    args = parser.parse_args()
    wad = Wad(args.wad)
    with args.output.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(("build", "view", "scene", "buttons", "refreshes", "distinct_frames", "world_flips",
                         "visible_fps", "world_fps", "longest_hold", "bullets_used", "audio_range"))
        for label, path in (("production", args.baseline), (args.candidate_label, args.rom)):
            for mode, name in ((1, "Dithered + color"), (0, "Textured")):
                for row in trial(path, wad, mode):
                    writer.writerow((label, name, *row))
                    out.flush()
