"""Compare native grille depth and bitplanes with the full projection path."""

from pathlib import Path
from collections import Counter
import math
import re
import struct
import sys

sys.path.insert(0, "tests")
from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for

wad = Wad(Path("build/optimization-lab/round4/geometry-fixture.wad"))
sine = [
    int(s)
    for s in re.findall(
        r"-?\d+",
        Path("plugins/phobos/engine/include/sin128.inc").read_text().split("{")[1],
    )
]
assert len(sine) == 256


def snapshots(rom):
    data = rom.read_bytes()
    mission = Mission(data, wad, 6)
    camera = Camera(data, mission, 6, sound=True, readiness_refreshes=900)
    try:
        bank, off = mission.spawn
        sx, sy, _ = struct.unpack_from("<HHB", data, bank * 16384 + off)
        for x, y in ((sx, sy), (1697, 3136), (1674, 3292), (1593, 3615)):
            for yaw in [*range(0, 256, 8), 63, 65, 70, 127, 129, 191, 193, 255]:
                g = camera.view(x, y, yaw, 5)
                m = g.memory
                active = m[0xCE02]
                assert active in (0, 1), (x, y, yaw, active)
                yield (x, y, yaw), bytes(m[6, 0xDD00:0xDFD0]) if active else b""
    finally:
        camera.gb.stop(save=False)


def live(rom):
    data = rom.read_bytes()
    syms = symbols_for(rom)
    level = Mission(data, wad, 6)
    i, _, x, y, _ = encounter(level)
    tx, ty = level.actors[i][:2]
    yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
    camera = Camera(data, level, 6, sound=True, readiness_refreshes=900)
    errors = []
    counts = Counter()
    try:
        g = camera.view(x, y, yaw, 5)
        m = g.memory

        def at_entry(_):
            try:
                n = m[2, 0xA740]
                if not n:
                    return
                xx, yy = struct.unpack("<HH", bytes(m[0xC182:0xC186]))
                angle = m[0xC197]
                cs, sn = sine[(angle + 64) & 255], sine[angle]
                valid, old, px, py = struct.unpack("<BBHH", bytes(m[2, 0xA7F0:0xA7F6]))
                skipped = (
                    valid
                    and old == angle
                    and (xx - px) * cs >= 0
                    and (yy - py) * sn >= 0
                )
                if not skipped:
                    counts["reprojected"] += 1
                    return
                counts["reused"] += 1
                for face in m[2, 0xA744 : 0xA744 + n]:
                    at = (464 + face // 5) * 16384 + (face % 5) * 3072 + angle * 12
                    forward, across, dz, da = struct.unpack_from("<iihh", data, at)
                    z0 = (forward - xx * cs - yy * sn) // 64
                    assert z0 <= 0 and z0 + dz <= 0, (angle, face, xx, yy, z0, dz)
                    counts["endpoints"] += 2
            except Exception as exc:
                errors.append(exc)

        entry = syms["_project_masked_faces"]
        g.hook_register(entry >> 16, entry & 65535, at_entry, None)
        measure(g, ["up", "a"], 300)
        measure(g, ["right"], 120)
        assert not errors, errors[:2]
        assert counts["reused"] > 10 and counts["reprojected"] > 10, counts
        print(dict(counts))
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    before, after = map(Path, sys.argv[1:3])
    live(after)
    old, new = dict(snapshots(before)), dict(snapshots(after))
    diff = [key for key in old if old[key] != new[key]]
    assert not diff, diff[:4]
    assert any(new.values())
    print(
        len(new),
        "matched views,",
        sum(bool(v) for v in new.values()),
        "with visible masks",
    )
