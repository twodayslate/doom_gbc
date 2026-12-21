"""Compare the cartridge shortlist with full projection and LCD bounds."""

from pathlib import Path
import sys
import math
import struct
import re
import json
from collections import Counter

sys.path.insert(0, "tests")
from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for

base = Path(__file__).resolve().parent
inc = Path("plugins/phobos/engine/include")


def values(name):
    t = (inc / (name + ".inc")).read_text().split("{", 1)[1].split("}", 1)[0]
    return list(map(int, re.findall(r"-?\d+", t)))


sine = values("sin128")
scale = values("actor_scale_x")
margin = values("flat_margin")
assert len(scale) == len(sine) == 256


def visible_cells():
    # Compute the camera cone independently of the mask packing and the
    # assembly range shortcuts. The projection below uses exact ranges.
    cells = set()
    for h in range(16):
        normals = [h * math.tau / 16 + s * math.radians(31.75) for s in (-1, 1)]
        for y in range(-8, 8):
            for x in range(-8, 8):
                if (x in (-1, 0) and y in (-1, 0)) or all(
                    (x + (math.cos(a) > 0)) * math.cos(a)
                    + (y + (math.sin(a) > 0)) * math.sin(a)
                    >= -4 / 128
                    for a in normals
                ):
                    cells.add(h * 256 + (y + 8) * 16 + x + 8)
    return cells


visible = visible_cells()


def validate_masks():
    # Validate every heading and signed cell, including the asymmetric
    # integer intervals either side of zero. No coarse rejection can
    # remove an object within its class's precise square range.
    cells = values("actor_visibility")
    assert len(cells) == 4096
    for cell, bits in enumerate(cells):
        if cell not in visible:
            assert bits == 0
            continue
        x, y = (cell & 15) - 8, ((cell >> 4) & 15) - 8

        def intersects(radius):
            return all(
                c * 128 <= radius and (c + 1) * 128 - 1 >= -radius for c in (x, y)
            )

        mask = 1 | (2 if intersects(224) else 0) | (4 if intersects(352) else 0)
        assert bits == mask, (cell, bits, mask)
    print("Validated", len(cells), "visibility cells")


def signed(x):
    return (x + 32768) % 65536 - 32768


def projected(x, y, yaw, active, objects, totals=None):
    cs = sine[(yaw + 64) & 255]
    sn = sine[yaw]

    def rot(dx, dy):
        return signed((dx // 2) * cs + (dy // 2) * sn) >> 5

    out = []
    for i in active:
        px, py, k, state = struct.unpack_from("<HHBB", objects, 6 * i)
        dx = px - x
        dy = py - y
        if k in (26, 255) or (k == 20 and state >= 128):
            continue
        length = max(abs(dx), abs(dy))
        if length > 900:
            continue
        cell = ((yaw + 8) & 255) // 16 * 256 + ((dy >> 7) + 8) * 16 + (dx >> 7) + 8
        if cell not in visible:
            continue
        if k < 6 and not state and length > 224:
            continue
        if k >= 6 and not 10 <= k <= 12 and length > (352 if k == 20 else 176):
            continue
        z = rot(dx, dy)
        if not 9 <= z <= 900:
            continue
        lat = rot(dy, -dx)
        if abs(lat) > z + margin[k] + 2:
            continue
        if z >= 640:
            screen = (
                80
                + lat
                * [32, 31, 30, 29, 29, 28, 28, 27, 26, 26, 25, 25, 24, 24, 23, 23, 23][
                    z // 16 - 40
                ]
                // 256
            )
        elif abs(lat) > z + z // 2:
            screen = 80 + int(lat * 80 / z)
        else:
            screen = (
                80 + signed(lat * scale[z if z < 128 else 128 + (z - 128) // 4]) // 256
            )
        if screen != -128:
            out.insert(0, (i, z, screen, k))
    ordered = sorted(out, key=lambda a: a[1])
    selected = [a for a in ordered if -32 <= a[2] < 192][:6]
    if totals is not None:
        # Run both selection rules on exactly the same simulated positions.
        totals["old_slots_outside_view"] += sum(
            not -32 <= a[2] < 192 for a in ordered[:6]
        )
        totals["newly_eligible"] += sum(a not in ordered[:6] for a in selected)
    return selected


def run(rom):
    validate_masks()
    d = rom.read_bytes()
    sy = symbols_for(rom)
    entry = sy["_filter_actors"]
    bank, addr = entry >> 16, entry & 65535
    b = sy["_doom_main"] >> 16
    page = d[b * 16384 : (b + 1) * 16384]
    sig = bytes([30, bank, 33, addr & 255, addr >> 8, 205])
    assert page.count(sig) == 1
    finish = 0x4000 + page.index(sig) + 8
    totals = Counter()
    wad = Wad(Path("build/optimization-lab/round4/geometry-fixture.wad"))
    for n in range(1, 10):
        m = Mission(d, wad, n)
        i, _, x, y, _ = encounter(m)
        tx, ty = m.actors[i][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        for route in ("up+a", "down+left", "up+right"):
            c = Camera(d, m, n, sound=True, readiness_refreshes=900)
            try:
                g = c.view(x, y, yaw, 5)
                r = g.memory
                fail = []

                def check(_):
                    try:
                        reg = g.register_file
                        if (
                            r[reg.SP + 1] != b
                            or r[reg.SP + 2] + r[reg.SP + 3] * 256 != finish
                        ):
                            return
                        if reg.B or reg.C:
                            totals["fallback_or_nonprojected"] += 1
                            return
                        x, y = struct.unpack("<HH", bytes(r[0xC182:0xC186]))
                        count = int.from_bytes(r[0xC271:0xC273], "little")
                        ids = struct.unpack(
                            "<%dH" % count, bytes(r[4, 0xD900 : 0xD900 + count * 2])
                        )
                        exp = projected(
                            x, y, r[0xC197], ids, bytes(r[4, 0xD000:0xD8F0]), totals
                        )
                        actual = [
                            a[:4]
                            for a in struct.iter_unpack(
                                "<HHhBBb", bytes(r[0xC208:0xC23E])
                            )
                        ][: r[0xC23E]]
                        if exp != actual:
                            fail.append((x, y, r[0xC197], exp, actual))
                        totals["lists"] += 1
                        totals["visible"] += len(actual)
                        totals["active"] += len(ids)
                    except Exception as e:
                        fail.append(repr(e))

                g.hook_register(0, sy["___sdcc_bcall_ehl"] + 10, check, None)
                measure(g, route.split("+"), 300)
                assert not fail, (n, route, len(fail), fail[:2])
            finally:
                c.gb.stop(save=False)
        print(n, dict(totals), flush=True)
    assert totals["lists"] > 800
    print(json.dumps(totals))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
