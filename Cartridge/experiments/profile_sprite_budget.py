"""Measure gameplay turns with and without the native sprite pass on a private ROM copy."""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_fps import REFRESH_HZ
from benchmark_live_turns import SCENES, measure
from test_episode_consistency import Camera, Mission, Wad


def object_code(symbols):
    address = next(int(line.split()[2], 16) for line in symbols.splitlines()
                   if line.startswith("DEF _video_objects "))
    bank, pc = divmod(address, 65536)
    assert bank and 0x4000 <= pc < 0x8000
    return bank, pc


def bypass_sprites(gb, symbols):
    bank, pc = object_code(symbols)
    # Patch emulator memory only, after the level has initialized its renderer.
    gb.memory[bank, pc:pc+2] = [0xaf, 0xc9]
    gb.memory[0xc000:0xc0a0] = bytes(160)


def bypass_world_actors(gb, symbols):
    # The drawing loop reads G.seen_count at C23E. The rest of gameplay
    # sees its original value, including across the banked return trampoline.
    saved = {}
    sites = set()

    def restore(pc):
        value = saved.pop((pc, gb.register_file.SP), None)
        if value is not None:
            gb.memory[0xc23e] = value

    def entered(_):
        sp = gb.register_file.SP
        pc = int.from_bytes(gb.memory[sp:sp+2], "little")
        assert pc < 0x4000
        if pc not in sites:
            gb.hook_register(0, pc, restore, pc)
            sites.add(pc)
        saved[pc, sp+2] = gb.memory[0xc23e]
        gb.memory[0xc23e] = 0

    gb.hook_register(*object_code(symbols), entered, None)


def run(rom, wad, output):
    data = rom.read_bytes()
    symbols = Path(str(rom) + ".debug/symbols.noi").read_text()
    with output.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(("sprite_pass", "view", "scene", "input", "refreshes",
                      "world_flips", "visible_frames", "visible_fps", "longest_hold", "world_fps"))
        for label in ("enabled", "hide world actors", "bypass whole pass"):
            mission = Mission(data, wad, 1)
            for scene, x, y, yaw in SCENES:
                for mode, view in ((1, "Dithered + color"), (0, "Textured")):
                    camera = Camera(data, mission, 1, sound=True)
                    try:
                        gb = camera.view(x-mission.ox, mission.oy-y, yaw, mode)
                        if label == "hide world actors":
                            bypass_world_actors(gb, symbols)
                        elif label == "bypass whole pass":
                            bypass_sprites(gb, symbols)
                        gb.tick(90, True, True)
                        pages, frames, fps, gap = measure(gb, "right", 360)
                        out.writerow((label, view, scene, "right", 360, pages, frames, fps, gap,
                                      round(pages*REFRESH_HZ/360, 2)))
                    finally:
                        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("rom", "wad", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    run(args.rom, Wad(args.wad), args.output)
