"""Compare turning at the two Hangar starts over the shared 128 x 112 viewport."""
import argparse
import csv
from io import BytesIO
from pathlib import Path

from pyboy import PyBoy

from benchmark_sprite_splits import Camera, Mission, REFRESH_HZ, Wad


def reference_start(path):
    gb = PyBoy(BytesIO(path.read_bytes()), window="null", sound_emulated=True)
    gb.set_emulation_speed(0)
    gb.tick(240, True, True)
    for _ in range(3):  # New Game, Knee-Deep in the Dead, Hurt Me Plenty
        gb.button("a", 6)
        gb.tick(6, True, True)
        gb.tick(55, True, True)
    gb.tick(240, True, True)
    return gb


def shared_view(gb):
    region = gb.screen.ndarray[:112, 16:144]
    return region.tobytes(), region[35:80, :24].tobytes() + region[35:80, -24:].tobytes()


def turns(gb, label, directory=None):
    start = BytesIO()
    gb.save_state(start)
    duration = 720
    for buttons in (("right",), ("right", "a")):
        start.seek(0)
        gb.load_state(start)
        gb.tick(90, True, True)
        previous, previous_edges = shared_view(gb)
        for key in buttons:
            gb.button_press(key)
        views = edges = longest = last = 0
        for frame in range(1, duration + 1):
            gb.tick(1, True, True)
            current, current_edges = shared_view(gb)
            if current != previous:
                views += 1
                longest = max(longest, frame - last)
                last = frame
            edges += current_edges != previous_edges
            previous, previous_edges = current, current_edges
            if directory and frame == 90:
                gb.screen.image.save(directory / f"{label}-{'-'.join(buttons)}.png")
        rate = REFRESH_HZ / duration
        yield (label, "+".join(buttons), duration, views, edges, round(views * rate, 2),
               round(edges * rate, 2), max(longest, duration - last))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="Kweepa/DoomA8 doomgbc.gbc")
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(("rom", "input", "refreshes", "central_view_changes", "peripheral_changes",
                      "central_fps", "peripheral_fps", "longest_hold"))
        reference = reference_start(args.reference)
        try:
            out.writerows(turns(reference, "DoomA8 GBC", args.screenshots))
        finally:
            reference.stop(save=False)
        rom = args.rom.read_bytes()
        level = Mission(rom, Wad(args.wad), 1)
        camera = Camera(rom, level, 1, sound=True)
        try:
            gb = camera.view(1056 - level.ox, level.oy + 3616, 64, 1)
            out.writerows(turns(gb, "our cartridge", args.screenshots))
        finally:
            camera.gb.stop(save=False)


if __name__ == "__main__":
    main()
