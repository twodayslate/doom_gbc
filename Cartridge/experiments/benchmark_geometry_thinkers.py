"""Time the span renderer with and without the original level simulation."""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_fps import REFRESH_HZ
from benchmark_live_turns import SCENES
from test_episode_consistency import Camera, Mission, Wad


def turn(gb, fire):
    hp, ammo = gb.memory[0xc19b], gb.memory[0xc19d]
    gb.button_press("right")
    if fire:
        gb.button_press("a")
    last_image = gb.screen.ndarray[:112].tobytes()
    page = gb.memory[0xff40] & 8
    elapsed = changes = flips = last = longest = 0
    for _ in range(360):
        gb.tick(1, True, True)
        if gb.memory[0xc1a4] != 1:
            break
        elapsed += 1
        current = gb.screen.ndarray[:112].tobytes()
        if current != last_image:
            changes += 1
            longest = max(longest, elapsed-last)
            last, last_image = elapsed, current
        next_page = gb.memory[0xff40] & 8
        flips += next_page != page
        page = next_page
    assert elapsed
    return (elapsed, round(changes*REFRESH_HZ/elapsed, 2), flips, max(longest, elapsed-last),
            hp, gb.memory[0xc19b], ammo, gb.memory[0xc19d])


def run(original, live, wad, output):
    with output.open("w", newline="") as out:
        rows = csv.writer(out)
        rows.writerow(("simulation", "scene", "buttons", "live_objects", "refreshes",
                       "visible_fps", "world_flips", "longest_hold", "hp_start", "hp_end",
                       "ammo_start", "ammo_end"))
        for label, path in (("geometry only", original), ("live simulation", live)):
            data = path.read_bytes()
            mission = Mission(data, wad, 1)
            for scene, x, y, yaw in SCENES:
                for fire in (False, True):
                    cam = Camera(data, mission, 1, sound=True)
                    try:
                        gb = cam.view(x-mission.ox, mission.oy-y, yaw, 1, geometry=True)
                        gb.tick(90, True, True)
                        count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
                        assert bool(count) == (label == "live simulation")
                        result = turn(gb, fire)
                        if fire and count:
                            assert result[-1] < result[-2]
                        rows.writerow((label, scene, "right+a" if fire else "right", count, *result))
                    finally:
                        cam.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "live", "wad", "output"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    run(args.original, args.live, Wad(args.wad), args.output)
