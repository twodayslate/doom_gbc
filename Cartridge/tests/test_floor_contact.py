"""Exercise real movement across a ledge with two controlled sector pulses."""
import argparse
from pathlib import Path

from benchmark_combat import Camera, Mission, Wad
from command_history import symbols_for
from test_cartridge import position

CENTER, SUPPORT, FLOOR_CLOCK, HEALTH = 0xCCF8, 0xC2F9, 0xCDC7, 0xC19B
WALKWAY, POOL = 5, 13


def run(rom, wad, mode):
    data = rom.read_bytes()
    mission = Mission(data, wad, 1)
    camera = Camera(data, mission, 1, sound=True, readiness_refreshes=900)
    try:
        gb = camera.view(2584, 1072, 64, mode, hidden=range(len(mission.actors)))
        r = gb.memory
        observations = []
        start = r[HEALTH]

        def on_special(_):
            if r[CENTER] != POOL or len(observations) >= 3:
                return
            support = r[SUPPORT]
            if not observations and support == WALKWAY:
                # Put the next 32-tic pulse at the very lip. All other
                # position, collision, suit, armor and HP logic is live.
                r[FLOOR_CLOCK] = 0
            elif len(observations) == 1 and support == POOL:
                # Probe the exact first grounded tic independently.
                r[FLOOR_CLOCK] = 0
            elif len(observations) != 2:
                return
            observations.append((position(gb), support, r[HEALTH]))

        address = symbols_for(rom)["_combat_special_tick"]
        gb.hook_register(address >> 16, address & 65535, on_special, None)
        gb.button_press("up")
        for _ in range(480):
            gb.tick(1, False)
            if len(observations) == 3:
                break
        print(f"mode {mode}  {observations}", flush=True)
        assert [(s, hp) for _, s, hp in observations] == [
            (WALKWAY, start), (POOL, start), (POOL, start - 5)
        ], (mode, observations)
        assert observations[0][0][1] < observations[1][0][1]
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    args = parser.parse_args()
    wad = Wad(args.wad)
    for quality in (5, 1, 3, 0):
        run(args.rom, wad, quality)
