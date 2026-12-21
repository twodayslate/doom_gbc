"""Count published playfield changes during an actorless toxic-pool turn.

Uses the emulated CGB LCD clock, not host execution time. Keeps the native
weapon, sound and geometry active; hides every map Thing to isolate rendering.
"""
import argparse
import hashlib
import json
from pathlib import Path

from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad


def benchmark(rom, wad, frames=600):
    data = rom.read_bytes()
    level = Mission(data, wad, 1)
    camera = Camera(data, level, 1)
    rows = []
    try:
        for mode, label in ((1, "dithered+color"), (0, "textured"), (3, "dithered")):
            gb = camera.view(3024-level.ox, level.oy+3278, 28, mode,
                             hidden=range(level.objects))
            previous = gb.screen.ndarray[:112].tobytes()
            page = gb.memory[0xff40] & 8
            yaw = gb.memory[0xc197]
            flips = changed = max_jump = last = 0
            intervals = []
            gb.button_press("right")
            for frame in range(frames):
                gb.tick(1, True)
                assert gb.memory[0xc1a4] == 1, "Turn left gameplay"
                current_yaw = gb.memory[0xc197]
                max_jump = max(max_jump, (current_yaw-yaw) % 256)
                yaw = current_yaw
                current_page = gb.memory[0xff40] & 8
                if current_page == page:
                    continue
                page = current_page
                flips += 1
                intervals.append(frame-last)
                last = frame
                picture = gb.screen.ndarray[:112].tobytes()
                changed += picture != previous
                previous = picture
            gb.button_release("right")
            rows.append({
                "mode": mode, "label": label, "lcd_refreshes": frames,
                "page_flips": flips, "changed_playfields": changed,
                "visible_fps": changed*REFRESH_HZ/frames,
                "max_yaw_change_per_refresh": max_jump,
                "mean_page_interval_refreshes": sum(intervals)/len(intervals)
                    if intervals else None,
            })
    finally:
        camera.gb.stop(save=False)
    return {"rom": str(rom.resolve()), "sha256": hashlib.sha256(data).hexdigest(),
            "refresh_hz": REFRESH_HZ, "mission": 1,
            "original_camera": [3024, -3278, 28], "button": "right",
            "actors_hidden": True, "measurements": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=600)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.frames <= 0:
        parser.error("--frames must be positive")
    report = benchmark(args.rom, Wad(args.wad), args.frames)
    text = json.dumps(report, indent=2)+"\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    print(text, end="")
