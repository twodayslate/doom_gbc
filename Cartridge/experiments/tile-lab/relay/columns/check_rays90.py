"""Check all 20 columns of every subpixel pass on E1M1.

The primary camera directory is blanked in emulator memory only. Project
the packed grid streams independently with floating-point trig and verify
each actual record in WRAM, including intersections behind open doors.
"""

from collections import Counter
from hashlib import sha256
import math
import struct
import sys

from check_grid90 import decode, stream
from compare_columns90 import ROMS, experiment
from compare_grid90 import GRID_HIT, save
import expand
from fans90 import RADIUS
import linker
from measure90 import camera, shots, VIEW_SHARED
from verify_motion import ROUTES

WIDTHS = (40, 80, 160)


def bearing(yaw, column, phase, passes):
    center = 8 * column + 8 * (phase + 0.5) / passes
    offset = math.floor(math.atan((center - 80) / 80) * 512 / math.pi)
    return (4 * yaw + offset) % 1024


def expected(rom, x, y, u10, doors, *, fine_path=False, bearings=64, read_path=stream):
    """Select at whole or fractional yaw and project at 1/1024-turn precision."""
    bank, slot, cx, cy = decode(rom, x, y)

    def shift(n):
        return min(16, max(-16, (((n + 128) % 256 - 128 + 4) // 8) * 8))

    yaw = ((u10 + 2) // 4) % 256
    theta = (u10 + 0.5) * math.pi / 512 if fine_path else yaw * math.pi / 128
    direction = math.atan2(
        shift(y - cy) + RADIUS * math.sin(theta),
        shift(x - cx) + RADIUS * math.cos(theta),
    )
    path = read_path(
        rom, bank, slot, round(direction * bearings / math.tau + 1e-10) % bearings
    )
    a = abs((u10 + 0.5 + 256) % 512 - 256)
    output = bytearray()
    z = 0
    for w, s in zip(path[::2], path[1::2], strict=True):
        side = w & 1
        pos = ((x, y)[side] + 2) // 4
        dist = abs((2 * (w & 254) - pos + 256) % 512 - 256)
        phi = (256 - a if side else a) * math.pi / 512
        z = max(z, min(255, max(1, round(dist / math.cos(phi)))))
        tangent = round(dist * 4 * math.tan(phi)) % 256
        flag = {126: 254, 127: 255}.get(s, 253 if s in doors else s)
        output.extend([255 if s == 126 else z, 16 * side, tangent, flag])
        if flag >= 253:
            return bytes(output), s if flag == 253 else None
    raise AssertionError("missing ray terminator")


def exercise(
    rom, width, *, phase_addr=0xD6F0, fine_path=False, bearings=64, read_path=stream,
    single_phase=None,
):
    passes = width // 20
    slots = {(p, c) for p in range(passes) for c in range(20)}
    cam = camera(rom)
    gb = cam.gb
    m = gb.memory
    counts = Counter(grid=0, bsp=0, dense=0, rays=0, multi=0, door_stops=0)
    errors = []
    seen = set()
    yaws = set()

    def watch(_):
        if errors:
            return
        try:
            x, y = struct.unpack("<HH", bytes(m[0xC182:0xC186]))
            yaw, phase, column = m[0xC197], m[phase_addr], m[0xFFA8]
            if phase == single_phase:
                # v121 uses the middle of the tile during a close lift.
                # A static pose still has to visit every slot below.
                assert passes == 2
                u10 = bearing(yaw, column, 0, 1)
                assert 0 <= column < 20
                counts["single_rays"] += 1
            else:
                assert (phase, column) in slots, (width, phase, column)
                u10 = bearing(yaw, column, phase, passes)
            doors = {
                s
                for s in (4, 68, 76, 81)
                if (m[0xC500 + s * 8] ^ 128) >= (m[0xC501 + s * 8] ^ 128)
            }
            ref, door = expected(
                rom,
                x,
                y,
                u10,
                doors,
                fine_path=fine_path,
                bearings=bearings,
                read_path=read_path,
            )
            actual = bytes(m[0xD700 : 0xD700 + len(ref)])
            assert actual == ref, (
                width,
                x,
                y,
                yaw,
                phase,
                column,
                u10,
                doors,
                actual.hex(),
                ref.hex(),
            )
            if door is not None:
                assert door == m[0xFF9D]
            counts["rays"] += 1
            counts["door_stops"] += int(door is not None)
            counts["multi"] += int(len(ref) > 4)
            seen.add((phase, column))
            yaws.add(yaw)
        except Exception as exc:
            errors.append(exc)

    def check():
        if errors:
            raise errors[0]

    def pose(x, y, yaw, opened=()):
        seen.clear()
        yaws.clear()
        cam.view(x, y, yaw, VIEW_SHARED, opened=opened)
        check()
        assert yaws == {yaw} and seen == slots, (
            width,
            x,
            y,
            yaw,
            yaws,
            sorted(slots - seen),
        )

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        gb.hook_register(115, 0x418D, watch, None)
        for h, name in ((GRID_HIT, "grid"), (linker.BSP, "bsp"), (linker.HIT, "dense")):
            gb.hook_register(*h, lambda key: counts.update([key]), name)

        cases = [s for s in shots()[0] if s.background]
        assert len(cases) == 123
        for case in cases:
            x, y, a = case.camera[:3]
            pose(x - cam.m.ox, cam.m.oy - y, a, case.opened)
        counts["poses"] = len(cases)
        counts["poses_rays"] = counts["rays"]

        for x, y, a in [
            (1859, 1616, 192),
            (2264, 496, 0),
            (3828, 1278, 28),
            (2935, 518, 220),
        ]:
            pose(x, y, a)
            gb.button_press("right")
            gb.tick(170, True)
            gb.button_release("right")
            gb.tick(12, True)
            check()
            assert len(yaws) > 1, ("no turn", width, x, y, a)
            counts["turns"] += 1

        start, commands = ROUTES["door"]
        pose(*start)
        heights = {m[0xC521]}
        for key, duration in commands:
            if key:
                gb.button_press(key)
            # A slow frame can exceed the original 8- or 10-refresh tap.
            # Allow the use button to span one frame in this functional test.
            if key == "b":
                duration = max(48, duration)
            for _ in range(duration):
                gb.tick(1, True)
                heights.add(m[0xC521])
                check()
            if key:
                gb.button_release(key)
        counts["door_heights"] = len(heights)
        assert len(heights) > 1
    finally:
        gb.stop(save=False)
    assert (
        counts["poses_rays"] >= width * len(cases)
        and counts["rays"] > counts["poses_rays"]
        and counts["door_stops"]
        and counts["multi"]
        and counts["grid"]
        and not counts["bsp"]
        and not counts["dense"]
    ), counts
    return dict(counts)


def run(args):
    widths = [int(arg.removeprefix("w")) for arg in args] or list(WIDTHS)
    with experiment():
        rows = []
        for width in widths:
            if width not in WIDTHS:
                raise ValueError("Use 40, 80 or 160")
            tag = f"w{width}"
            rom = ROMS[tag].read_bytes()
            stats = exercise(rom, width)
            assert ROMS[tag].read_bytes() == rom
            row = dict(
                build=tag,
                width=width,
                passes=width // 20,
                **stats,
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
            save("check-rays-" + tag, [row])
        if sorted(widths) == list(WIDTHS):
            save("check-rays", rows)


if __name__ == "__main__":
    run(sys.argv[1:])
