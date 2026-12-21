"""Compare original Tex level scripts and the Doom port on the same emulated CGB clock."""
import argparse
import csv
import hashlib
import sys
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path

from pyboy import PyBoy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_fps import REFRESH_HZ
from benchmark_half_height import cameras
from test_episode_consistency import Camera, Mission, Wad

PROTOTYPE_SHA256 = "4bf0059da50d4f4438fe79ccc18b394e658d800eefa1cb2d0338639cbf0ce185"
REFRESHES = 360


@contextmanager
def tex_level(rom, level):
    # The main menu repeatedly resets in PyBoy. Set the script cursor once,
    # before its first dispatch. The original opcode loads and initializes the level.
    gb = PyBoy(BytesIO(rom), window="null", cgb=True, sound_emulated=False)
    gb.set_emulation_speed(0)
    start = 0x2C7 + 12 * (level - 1)
    offset = 0x34 * 0x4000 + 0x3B1A + start
    assert rom[offset:offset + 3] == bytes((2, 0x35, level - 1))
    entered = False

    def enter(_):
        nonlocal entered
        if not entered:
            gb.memory[0xFFE8] = start >> 8
            gb.memory[0xFFE9] = start & 255
            entered = True

    try:
        gb.hook_register(0, 0x3426, enter, None)
        gb.tick(125, True)
        gb.hook_deregister(0, 0x3426)
        assert entered and gb.memory[0xC946] == level - 1
        assert bytes(gb.memory[0xFF9B:0xFF9E]) == bytes.fromhex("c3 c8 23")
        yield gb
    finally:
        gb.stop(save=False)


def measure(gb, game, scene, buttons, capture=None):
    tex = game == "Tex"
    viewport = slice(8, 136) if tex else slice(0, 112)

    def picture():
        pixels = gb.screen.ndarray
        sides = pixels[40:96, :48].tobytes() + pixels[40:96, 112:].tobytes()
        return pixels[viewport].tobytes(), sides

    page = gb.memory[0xFF40] & 8
    old_view, old_sides = picture()
    changes = sides_changes = swaps = previous = longest = 0
    blank = gb.memory[0xC8C6]
    vblanks = 0
    for button in buttons:
        gb.button_press(button)
    for tick in range(1, REFRESHES + 1):
        gb.tick(1, True, not tex)
        view, sides = picture()
        if view != old_view:
            changes += 1
            longest = max(longest, tick - previous)
            previous = tick
        sides_changes += sides != old_sides
        lcd_page = gb.memory[0xFF40] & 8
        swaps += lcd_page != page
        old_view, old_sides, page = view, sides, lcd_page
        if tex:
            assert gb.memory[0xFF9C] == 0xC8 and gb.memory[0xFF9D] == 0x23
            now = gb.memory[0xC8C6]
            vblanks += (now - blank) & 255
            blank = now
        else:
            assert gb.memory[0xC1A4] == 1
        if capture:
            capture.write(gb.screen.ndarray.tobytes())
    if tex:
        assert vblanks == REFRESHES, (scene, vblanks)
    rate = REFRESH_HZ / REFRESHES
    return (game, scene, "+".join(buttons) or "idle", REFRESHES, changes, sides_changes, swaps,
            round(changes * rate, 2), round(sides_changes * rate, 2), round(swaps * rate, 2),
            max(longest, REFRESHES - previous))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tex", required=True, type=Path)
    parser.add_argument("--doom", required=True, type=Path)
    parser.add_argument("--wad", required=True, type=Path)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--capture-dir", type=Path, help="Optional 160x144 RGBA streams, one per combat run")
    args = parser.parse_args()
    tex = args.tex.read_bytes()
    if hashlib.sha256(tex).hexdigest() != PROTOTYPE_SHA256:
        parser.error("The script offsets require the preserved March 2000 Maze B prototype.")
    if args.capture_dir:
        args.capture_dir.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="") as out:
        rows = csv.writer(out)
        rows.writerow(("game", "scene", "input", "lcd_refreshes", "changed_views", "changed_peripheral_views",
                       "bg_map_flips", "view_fps", "peripheral_fps", "map_flip_hz", "longest_view_hold_refreshes"))
        for level, scene, approach in ((1, "Level 1 cactus corridor", 0), (3, "Level 3 tank room", 58)):
            for buttons in ((), ("right",), ("left",), ("right", "a"), ("a",)):
                with tex_level(tex, level) as gb:
                    if approach:
                        gb.button_press("up")
                        gb.tick(approach, True)
                        gb.button_release("up")
                        gb.tick(1, True)
                    if args.capture_dir and level == 3 and buttons == ("right", "a"):
                        with (args.capture_dir / "tex.rgba").open("wb") as capture:
                            rows.writerow(measure(gb, "Tex", scene, buttons, capture))
                    else:
                        rows.writerow(measure(gb, "Tex", scene, buttons))
        for level_number in range(2, 8):
            with tex_level(tex, level_number) as gb:
                rows.writerow(measure(gb, "Tex", f"Level {level_number} spawn", ("right", "a")))
        doom = args.doom.read_bytes()
        level = Mission(doom, Wad(args.wad), 1)
        for scene, pose, buttons in cameras(level):
            if scene not in ("Computer room", "Entrance"):
                continue
            camera = Camera(doom, level, 1, sound=True)
            try:
                gb = camera.view(*pose, 1)
                gb.tick(90, True, True)
                if args.capture_dir and scene == "Computer room" and buttons == ("right", "a"):
                    with (args.capture_dir / "doom.rgba").open("wb") as capture:
                        rows.writerow(measure(gb, "Doom", scene, buttons, capture))
                else:
                    rows.writerow(measure(gb, "Doom", scene, buttons))
            finally:
                camera.gb.stop(save=False)


if __name__ == "__main__":
    main()
