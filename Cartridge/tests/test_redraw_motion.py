"""Check identical movement with and without extra background redraws.
Drive the same sustained movement at an obstructed angle. Simulate extra
invalidations only at game_tick entry, comparing simulation time, not LCD time.
"""

import math
import sys
import struct
from pathlib import Path

sys.path.insert(0, "tests")
from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for


def run(rom):
    data = rom.read_bytes()
    m = Mission(
        data, Wad(Path("build/optimization-lab/round4/geometry-fixture.wad")), 8
    )
    i, _, x, y, _ = encounter(m)
    tx, ty = m.actors[i][:2]
    yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
    syms = symbols_for(rom)

    def record(invalidate):
        cam = Camera(data, m, 8, sound=True, readiness_refreshes=900)
        try:
            g = cam.view(x, y, yaw, 5)
            mem = g.memory
            trace = {}
            errors = []

            def monitor(_):
                try:
                    idx = mem[0xCD14]
                    if idx in trace:
                        return
                    trace[idx] = (
                        mem[0xCD16],
                        *struct.unpack("<HH", bytes(mem[0xC182:0xC186])),
                        mem[0xCD3D],
                        *struct.unpack("<hhHH", bytes(mem[0xCD30:0xCD38])),
                        mem[0xC19B],
                        mem[0xC19D],
                    )
                    if invalidate and mem[0xCD3D] and not mem[0xC1A6]:
                        mem[0xC1A6] = 2
                except Exception as err:
                    errors.append(err)

            label = syms["_game_tick"]
            g.hook_register(label >> 16, label & 65535, monitor, None)
            g.button_press("up")
            g.button_press("a")
            for _ in range(350):
                g.tick(1, True)
                if len(trace) >= 120:
                    break
            assert not errors and len(trace) >= 120, (errors, len(trace))
            return list(trace.values())[:120]
        finally:
            cam.gb.stop(save=False)

    a, b = record(False), record(True)
    assert [r[0] for r in a] == [r[0] for r in b]
    blocked = sum(bool(r[3]) for r in a)
    diff = [(i, r, v) for i, (r, v) in enumerate(zip(a, b)) if r != v]
    print(
        "ticks",
        len(a),
        "blocked",
        blocked,
        "mismatches",
        len(diff),
        "position changes",
        sum(r[1:3] != v[1:3] for i, r, v in diff),
        "first",
        diff[:1],
    )
    assert blocked and not diff


if __name__ == "__main__":
    run(Path(sys.argv[1]))
