"""Measure moving scenery and whole playfield changes across held-input combat runs."""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad, encounter


def scenes(level, number):
    if number == 1:
        x, y = 2131 - level.ox, level.oy + 2518
        for yaw, buttons in ((220, "right+a"), (188, "right+a"), (252, "left+a"),
                             (220, "right"), (220, "left")):
            yield "Computer room", (x, y, yaw), buttons
        yield "Entrance", (1056 - level.ox, level.oy + 3616, 64), "right"
    _, _, x, y, yaw = encounter(level)
    yield "Enemy pair", (x, y, yaw), "a" if number == 1 else "right+a"


def pixels(gb):
    screen = gb.screen.ndarray
    return screen[:112].tobytes(), screen[40:96, :48].tobytes() + screen[40:96, 112:].tobytes()


def run(gb, buttons, refreshes):
    gb.tick(90, True, True)
    previous, sides = pixels(gb)
    page = gb.memory[0xff40] & 8
    changes = scenery = flips = elapsed = longest = last = 0
    for key in buttons.split("+"):
        gb.button_press(key)
    for _ in range(refreshes):
        gb.tick(1, True, True)
        if gb.memory[0xc1a4] != 1:
            break
        elapsed += 1
        view, edges = pixels(gb)
        if view != previous:
            changes += 1
            longest = max(longest, elapsed - last)
            last = elapsed
        scenery += edges != sides
        new_page = gb.memory[0xff40] & 8
        flips += new_page != page
        previous, sides, page = view, edges, new_page
    rate = REFRESH_HZ / elapsed if elapsed else 0
    return elapsed, changes, scenery, flips, round(changes * rate, 2), round(scenery * rate, 2), max(longest, elapsed-last)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--refreshes", type=int, default=720)
    parser.add_argument("--missions", type=int, nargs="+", default=[1, 3, 5], choices=range(1, 10))
    parser.add_argument("--mode", type=int, choices=(0, 1, 3), default=1,
                        help="0 textured, 1 dithered + color, 3 dithered")
    parser.add_argument("--encounters-only", action="store_true")
    args = parser.parse_args()
    wad, rom = Wad(args.wad), args.rom.read_bytes()
    with args.output.open("w", newline="") as f:
        output = csv.writer(f)
        output.writerow(("layout", "mode", "mission", "scene", "yaw", "input", "refreshes", "changed_views",
                         "changed_scenery", "map_flips", "visible_fps", "scenery_fps", "longest_hold"))
        for number in args.missions:
            level = Mission(rom, wad, number)
            for scene, pose, buttons in scenes(level, number):
                if args.encounters_only and scene != "Enemy pair":
                    continue
                camera = Camera(rom, level, number, sound=True)
                try:
                    gb = camera.view(*pose, args.mode)
                    output.writerow((args.label, args.mode, number, scene, pose[2], buttons,
                                     *run(gb, buttons, args.refreshes)))
                finally:
                    camera.gb.stop(save=False)


if __name__ == "__main__":
    main()
