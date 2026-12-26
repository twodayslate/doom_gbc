"""Verify every compressed stream, live projections, cache transitions and combat."""

from collections import Counter
from hashlib import sha256
import math
import struct
import sys
from unittest.mock import patch
import numpy as np

import banks90
import check_link
import expand
import fans90 as fan
import linker
from build_grid90 import TARGET, save
from compare_grid90 import GRID_HIT
from measure90 import camera, shots, VIEW_SHARED, measure, Camera, Mission, Wad, WAD
from precompute import load, OUT as WIDE
from test_episode_consistency import encounter

ANGLES = (
    -31,
    -29,
    -26,
    -23,
    -20,
    -17,
    -14,
    -10,
    -6,
    -2,
    2,
    6,
    10,
    14,
    17,
    20,
    23,
    26,
    29,
    31,
)


def decode(rom, x, y):
    i = 20 * fan.PAGE + 0x800 + 2 * ((y // 128) * 37 + x // 128)
    b, p = rom[i : i + 2]
    j = b * fan.PAGE + (p - 64) * 256 + ((y // 16) % 8) * 32 + ((x // 16) % 8) * 4
    bank, slot, cx, cy = rom[j : j + 4]
    return bank, slot, cx, cy


def stream(rom, bank, slot, bearing):
    j = bank * fan.PAGE + slot * 128 + 2 * bearing
    p = (bank - 1) * fan.PAGE + int.from_bytes(rom[j : j + 2], "little")
    start = p
    for _ in range(64):
        p += 2
        if rom[p - 1] >= 126:
            assert p <= (bank + 1) * fan.PAGE
            return rom[start:p]
    raise ValueError("unterminated ray")


def verify_all(rom):
    m = fan.level()
    opt = fan.optical(m)
    n = 0
    counts = Counter()
    for x, y, s, cells in fan.cameras(m, 3):
        b, slot, cx, cy = decode(rom, x, y)
        assert (cx, cy) == (x % 256, y % 256)
        for r, c in cells:
            assert decode(rom, c * 16 + 8, r * 16 + 8) == (b, slot, cx, cy)
        for i, path in enumerate(fan.paths(opt, x, y)):
            assert stream(rom, b, slot, i) == path
            counts[len(path) // 2] += 1
        n += 1
    assert sum(counts.values()) == 64 * n
    return dict(
        cameras=n,
        paths=sum(counts.values()),
        max_events=max(counts),
        events=sum(k * v for k, v in counts.items()),
    )


def expected(rom, x, y, yaw, doors):
    b, slot, cx, cy = decode(rom, x, y)

    def shift(n):
        return min(16, max(-16, (((n + 128) % 256 - 128 + 4) // 8) * 8))

    theta = yaw * math.pi / 128
    phase = math.atan2(
        shift(y - cy) + fan.RADIUS * math.sin(theta),
        shift(x - cx) + fan.RADIUS * math.cos(theta),
    )
    path = stream(rom, b, slot, round(phase * 32 / math.pi + 1e-10) % 64)
    output = bytearray()
    z = 0
    a = min(63, abs((yaw + 64) % 128 - 64))
    for w, s in zip(path[::2], path[1::2], strict=True):
        side = w & 1
        pos = ((x, y)[side] + 2) // 4
        dist = abs((2 * (w & 254) - pos + 256) % 512 - 256)
        phi = (64 - a if side else a) * math.pi / 128
        z = max(z, min(255, max(1, round(dist / max(math.cos(phi), 1e-8)))))
        tangent = round(dist * 4 * math.tan(phi)) % 256
        flag = {126: 254, 127: 255}.get(s, 253 if s in doors else s)
        output.extend([255 if s == 126 else z, 16 * side, tangent, flag])
        if flag >= 253:
            break
    return bytes(output), s if flag == 253 else None


def exercise(rom, *, raster_bank=232):
    # Disabled dense directory here only. All gameplay timings are separate.
    c = camera(rom)
    g = c.gb
    m = g.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    counts = Counter()
    errors = []

    def watch(_):
        if errors:
            return
        try:
            x, y = struct.unpack("<HH", bytes(m[0xC182:0xC186]))
            yaw = (m[0xC197] + ANGLES[m[0xFFA8]]) % 256
            doors = {
                s
                for s in (4, 68, 76, 81)
                if (m[0xC500 + s * 8] ^ 128) >= (m[0xC501 + s * 8] ^ 128)
            }
            ref, d = expected(rom, x, y, yaw, doors)
            actual = bytes(m[0xD700 : 0xD700 + len(ref)])
            assert actual == ref, (x, y, yaw, doors, actual.hex(), ref.hex())
            if d is not None:
                assert d == m[0xFF9D]
            counts["rays"] += 1
            counts["door_stops"] += int(d is not None)
            counts["multi"] += int(len(ref) > 4)
        except Exception as exc:
            errors.append(exc)

    try:
        g.hook_register(raster_bank, 0x418D, watch, None)
        for h, name in ((GRID_HIT, "grid"), (linker.BSP, "bsp"), (linker.HIT, "dense")):
            g.hook_register(*h, lambda key: counts.update([key]), name)
        for case in shots()[0]:
            if not case.background:
                continue
            c.view(
                case.camera[0] - c.m.ox,
                c.m.oy - case.camera[1],
                case.camera[2],
                VIEW_SHARED,
                opened=case.opened,
            )
            if errors:
                raise errors[0]
        for x, y, a in [
            (1859, 1616, 192),
            (2264, 496, 0),
            (3828, 1278, 28),
            (2935, 518, 220),
        ]:
            c.view(x, y, a, VIEW_SHARED)
            g.button_press("right")
            g.tick(170, True)
            g.button_release("right")
            g.tick(12, True)
            if errors:
                raise errors[0]
        # A real use/close/reopen sequence changes the aperture while
        # turning reuse can still see records from the preceding frame.
        from verify_motion import ROUTES

        start, commands = ROUTES["door"]
        c.view(*start, VIEW_SHARED)
        heights = set()
        for key, duration in commands:
            if key:
                g.button_press(key)
            for _ in range(duration):
                g.tick(1, True)
                heights.add(m[0xC521])
                if errors:
                    raise errors[0]
            if key:
                g.button_release(key)
        counts["door_heights"] = len(heights)
        assert len(heights) > 1
    finally:
        g.stop(save=False)
    assert (
        counts["rays"] > 20 * 123
        and counts["door_stops"]
        and not counts["bsp"]
        and not counts["dense"]
    )
    return dict(counts)


def mission_tests(data):
    wad = Wad(WAD)
    for n in range(1, 10):
        level = Mission(data, wad, n)
        actor, _, x, y, _ = encounter(level)
        tx, ty = level.actors[actor][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 128 / math.pi) % 256
        c = Camera(data, level, n, sound=True, readiness_refreshes=900)
        g = c.gb
        calls = []
        try:
            for h, tag in [
                (linker.HIT, "hit"),
                (linker.MISS, "miss"),
                (linker.BSP, "live"),
                (GRID_HIT, "grid"),
            ]:
                g.hook_register(*h, calls.append, tag)
            c.view(x, y, yaw, VIEW_SHARED)
            result = measure(g, ["right", "a"], 120)
            assert (
                result["end_mode"] == 1 and not result["overflow"] and result["shots"]
            )
            assert (
                abs(calls.count("miss") - calls.count("live") - calls.count("grid"))
                <= 1
            )
            if n > 1:
                assert "hit" not in calls and "grid" not in calls and "live" in calls
            else:
                assert "live" not in calls and "grid" in calls
            yield dict(
                mission=n,
                wide=calls.count("hit"),
                grid=calls.count("grid"),
                live=calls.count("live"),
                shots=result["shots"],
                overflow=result["overflow"],
            )
        finally:
            g.stop(save=False)


def run(args):
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    rom = TARGET.read_bytes()
    digest = sha256(rom).hexdigest()
    check_link.check_padding(rom)
    for step in args or ["coverage", "rays", "missions", "wide"]:
        if step == "coverage":
            rows = [verify_all(rom)]
        elif step == "rays":
            rows = [exercise(rom)]
        elif step == "missions":
            banks90.controls(rom)
            rows = list(mission_tests(rom))
        elif step == "wide":
            inputs = load(WIDE / "full")
            planes = np.load(WIDE / "full/maps160.npy")
            assert len(inputs) == 1336
            calls = []

            def observe(data):
                c = camera(data)
                for hook in (linker.BSP, GRID_HIT):
                    c.gb.hook_register(*hook, calls.append, hook)
                return c

            with patch.object(check_link, "camera", observe):
                record = check_link.check_entries(rom, inputs, planes)
            assert not calls
            record.update(check_link.check_transitions(rom, inputs))
            assert (
                record["guard_misses"] == record["restorations"] == 11
                and not record["untied_writes"]
            )
            rows = [record]
        else:
            raise ValueError(step)
        print(step, rows, flush=True)
        assert TARGET.read_bytes() == rom
        save("check-" + step, [dict(r, sha256=digest) for r in rows])


if __name__ == "__main__":
    run(sys.argv[1:])
