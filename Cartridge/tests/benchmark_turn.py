"""Measure complete controller turns at fixed Hangar viewpoints on the CGB clock."""
import argparse
import io
from pathlib import Path

from benchmark_fps import REFRESH_HZ
from test_walls import Reference, Wad, hangar_camera, select_view


def sweep(gb, button, intervals=None):
    yaw = gb.memory[0xc197]
    page = gb.memory[0xff40] & 8
    direction = 1 if button == "right" else -1
    distance = 0
    quarter = None
    previous = gb.screen.ndarray[:112].tobytes()
    flips = changes = 0
    last_flip = None
    gb.button_press(button)
    for frame in range(1, 1801):
        gb.tick(1, True)
        assert gb.memory[0xc1a4] == 1, "Turn left gameplay"
        current = gb.memory[0xc197]
        step = ((current - yaw + 128) % 256 - 128) * direction
        assert 0 <= step < 32, "Rotation reversed or jumped"
        distance += step
        yaw = current
        current_page = gb.memory[0xff40] & 8
        if current_page != page:
            if intervals is not None and last_flip is not None:
                intervals.append(frame - last_flip)
            last_flip = frame
            flips += 1
            page = current_page
            pixels = gb.screen.ndarray[:112].tobytes()
            changes += pixels != previous
            previous = pixels
        if distance >= 64 and quarter is None:
            quarter = frame / REFRESH_HZ
        if distance >= 256:
            gb.button_release(button)
            return frame, flips, changes, quarter
    raise RuntimeError("Could not complete a turn")


def benchmark(rom, wad):
    ref = Reference(Wad(wad))
    for scene, pose in (("Entrance", (*ref.start, 192)), ("Computer room", (2131, -2518, 220))):
        for mode, label in ((3, "mono"), (1, "color"), (0, "tex")):
            with hangar_camera(rom, ref, *pose) as gb:
                select_view(gb, mode)
                gb.tick(90, True)
                assert gb.memory[0xc2ff] == mode
                state = io.BytesIO()
                gb.save_state(state)
                for button in ("left", "right"):
                    state.seek(0)
                    gb.load_state(state)
                    frames, flips, changed, quarter = sweep(gb, button)
                    print(f"{scene:14} {label:5} {button:5}  "
                          f"{changed * REFRESH_HZ / frames:5.2f} distinct FPS  "
                          f"{flips * REFRESH_HZ / frames:5.2f} published FPS  "
                          f"90° {quarter:4.2f}s  360° {frames / REFRESH_HZ:4.2f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    args = parser.parse_args()
    benchmark(args.rom, args.wad)
