"""Time the native renderer phases during the Hangar computer-room benchmark."""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_half_height import REFRESHES
from test_episode_consistency import Camera, Mission, Wad


PHASES = ("draw_performance", "render_columns", "video_objects", "paint_billboards", "video_present")


def profile(rom, wad, buttons):
    data = rom.read_bytes()
    symbol_file = Path(str(rom) + ".debug") / "symbols.noi"
    symbols = {}
    for line in symbol_file.read_text().splitlines():
        if line.startswith("DEF "):
            _, name, value = line.split()[:3]
            symbols[name] = int(value, 16)

    level = Mission(data, wad, 1)
    camera = Camera(data, level, 1, sound=True)
    try:
        gb = camera.view(2131 - level.ox, level.oy + 2518, 220, 1)
        active = {}
        return_sites = set()
        cycles = Counter()
        calls = Counter()

        def exited(return_pc):
            call = active.pop((return_pc, gb.register_file.SP), None)
            if call:
                name, start = call
                cycles[name] += gb._cycles() - start

        def entered(name):
            # Banked calls return through a fixed-bank trampoline. Match its
            # stack depth too, since nested calls can share the return address.
            sp = gb.register_file.SP
            return_pc = int.from_bytes(gb.memory[sp:sp + 2], "little")
            assert return_pc < 0x4000, (name, return_pc)
            if return_pc not in return_sites:
                gb.hook_register(0, return_pc, exited, return_pc)
                return_sites.add(return_pc)
            active[(return_pc, sp + 2)] = (name, gb._cycles())
            calls[name] += 1

        for name in PHASES:
            address = symbols["_" + name]
            gb.hook_register(address >> 16, address & 0xffff, entered, name)
        gb.tick(90, True, True)
        start = gb._cycles()
        active = {key: (name, start) for key, (name, _) in active.items()}
        cycles.clear()
        calls.clear()
        for button in buttons:
            gb.button_press(button)
        gb.tick(REFRESHES, True, True)
        end = gb._cycles()
        for name, entry in active.values():
            cycles[name] += end - entry
        return [(name, calls[name], round(100 * cycles[name] / (end - start), 1)) for name in PHASES]
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True, nargs="+")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    wad = Wad(args.wad)
    with args.output.open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("rom", "buttons", "phase", "calls_started", "inclusive_percent"))
        for path in args.rom:
            for buttons in (("right",), ("right", "a")):
                for row in profile(path, wad, buttons):
                    writer.writerow((path.name, "+".join(buttons), *row))
