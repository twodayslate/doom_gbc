"""Measure published 3D frames over a fixed controller sequence in Hangar."""

import argparse
from pathlib import Path
from statistics import median

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parents[1]
# A CGB refresh takes 154 lines of 456 dots, at 4,194,304 dots/second.
REFRESH_HZ = 4194304 / (154 * 456)


def tap(gb, button):
    gb.button_press(button)
    gb.tick(9, False)
    gb.button_release(button)
    gb.tick(150, False)


def displayed_tiles(gb):
    # A synthesized tile has separate VRAM storage on the two pages. Compare
    # its actual pixels so alternating storage IDs cannot count as motion.
    page = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
    tiles = gb.memory[0,page:page+448]
    attrs = gb.memory[1,page:page+448]
    dynamic_ids = {base+i for base in (152,172,192,212) for i in range(4)}
    patterns = {}
    displayed = []
    for row in range(14):
        for i in range(32*row,32*row+20):
            tile, attr = tiles[i], attrs[i]
            if attr & 8 and tile in dynamic_ids:
                if tile not in patterns:
                    address = 0x8000+16*tile
                    patterns[tile] = bytes(gb.memory[1,address:address+16])
                displayed.append((attr,patterns[tile]))
            else:
                displayed.append((attr,tile))
    return displayed


def benchmark(rom, combat=False, mission=1):
    gb = PyBoy(str(rom), window="null", sound_emulated=False)
    try:
        gb.set_emulation_speed(0)
        gb.tick(175, False)
        if mission == 1:
            tap(gb, "start")
        else:
            tap(gb, "select")
            for _ in range(mission - 1):
                tap(gb, "right")
            tap(gb, "a")
        if combat:
            gb.button_press("a")
        intervals = []
        distinct = 0
        last = displayed_tiles(gb)
        route = (
            [("up", 10), ("right", 32), ("left", 32), ("down", 10)]
            if mission == 1
            else [("right", 42), ("left", 42)]
        )
        for button, count in route:
            gb.button_press(button)
            for _ in range(count):
                old_page = gb.memory[0xFF40] & 8
                for frames in range(1, 181):
                    gb.tick(1, False)
                    if gb.memory[0xFF40] & 8 != old_page:
                        break
                else:
                    raise RuntimeError(f"No completed 3D view while holding {button}")
                intervals.append(frames)
                current = displayed_tiles(gb)
                distinct += current != last
                last = current
            gb.button_release(button)
        return intervals, distinct
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument(
        "--combat",
        action="store_true",
        help="Hold Fire throughout the movement sequence",
    )
    parser.add_argument("--mission", type=int, choices=range(1, 10), default=1)
    args = parser.parse_args()
    values, distinct = benchmark(args.rom, args.combat, args.mission)
    fps = REFRESH_HZ * len(values) / sum(values)
    print(
        f"{len(values)} completed 3D views in {sum(values)} refreshes: {fps:.2f} FPS "
        f"(median {median(values):g} refreshes per view)"
    )
    print(
        f"{distinct} displayed backgrounds changed: {REFRESH_HZ * distinct / sum(values):.2f} distinct FPS"
    )
