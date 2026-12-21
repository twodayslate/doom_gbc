"""Compare all six weapon cycles during one matched Hangar computer-room fight."""
import argparse
import csv
import struct
from pathlib import Path

from benchmark_sprite_splits import Camera, Mission, REFRESH_HZ, Wad, pixels, run


def peak_line(gb):
    load = bytearray(144)
    for y, _, _, _ in struct.iter_unpack("4B", bytes(gb.memory[0xfe00:0xfea0])):
        for line in range(max(0, y - 16), min(144, y)):
            load[line] += 1
    return max(load)


def firing_run(gb, refreshes):
    gb.tick(90, True, True)
    gb.button_press("a")
    gb.button_press("right")
    previous, sides = pixels(gb)
    start_ammo = sum(gb.memory[0xc19d:0xc1a0])
    visible = scenery = peak = 0
    for _ in range(refreshes):
        # Keep a point-blank rocket from ending the run early. The real
        # damage, enemies, projectiles, sounds and animated HUD still run.
        gb.memory[0xc19b] = 200
        gb.tick(1, True, True)
        assert gb.memory[0xc1a4] == 1
        current, edges = pixels(gb)
        visible += current != previous
        scenery += edges != sides
        previous, sides = current, edges
        peak = max(peak, peak_line(gb))
    assert peak <= 10
    spent = start_ammo - sum(gb.memory[0xc19d:0xc1a0])
    rate = REFRESH_HZ / refreshes
    return visible, scenery, round(visible*rate, 2), round(scenery*rate, 2), spent, peak


def measure(rom, wad, label, refreshes):
    data = rom.read_bytes()
    level = Mission(data, wad, 1)
    camera = Camera(data, level, 1, sound=True)
    try:
        for mode in (1, 0, 3):
            for weapon in range(6):
                gb = camera.view(2131 - level.ox, level.oy + 2518, 220, mode)
                gb.memory[0xc198:0xc19a] = [weapon, 63]
                gb.memory[0xc19d:0xc1a0] = [200, 80, 80]
                result = firing_run(gb, refreshes)
                assert weapon in (0, 5) or result[-2] > 0
                yield label, mode, weapon, refreshes, *result
    finally:
        camera.gb.stop(save=False)


def barrel_turns(rom, wad, label):
    data = rom.read_bytes()
    level = Mission(data, wad, 1)
    camera = Camera(data, level, 1, sound=True)
    # Hangar map coordinates in the cartridge's local coordinate system.
    x, y, yaw = 2068, 1264, 0
    try:
        for mode in (1, 0, 3):
            for duration in (360, 720, 1440):
                gb = camera.view(x, y, yaw, mode)
                gb.memory[0xc198:0xc19a] = [1, 63]
                gb.memory[0xc19d:0xc1a0] = [200, 80, 80]
                yield label, mode, x, y, yaw, duration, *run(gb, "right", duration)
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--barrel-turns", action="store_true", help="Measure turns starting beside the Hangar barrel")
    args = parser.parse_args()
    with args.output.open("w", newline="") as f:
        out = csv.writer(f)
        wad = Wad(args.wad)
        if args.barrel_turns:
            out.writerow(("candidate", "mode", "x", "y", "yaw", "requested_refreshes", "refreshes",
                          "changed_views", "changed_edges", "page_flips", "visible_fps", "edge_fps", "longest_hold"))
            out.writerows(barrel_turns(args.rom, wad, args.label))
        else:
            out.writerow(("candidate", "mode", "weapon", "refreshes", "changed_views", "changed_edges",
                          "visible_fps", "edge_fps", "ammo_spent", "peak_objects_per_line"))
            out.writerows(measure(args.rom, wad, args.label, 720))
