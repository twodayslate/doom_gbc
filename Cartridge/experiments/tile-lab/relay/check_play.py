"""Check the live strip dispatcher during title/map transitions and gunfire.

Instrumentation runs only in these checks. Use bench_relay for FPS.
"""

import csv
from hashlib import sha256
import math
from unittest.mock import patch

import check_link
import linker
from measure90 import Camera, measure, Mission, VIEW_SHARED, Wad, WAD
from pair40 import OUT
from test_episode_consistency import encounter

# Shared tiles must call the new projector exactly once per live BSP pass.
PROJECT = (249, 0x42C3)


def missions(data, width):
    """Verify angular offsets, pass order, active controls and sound queues."""
    assert width in (20, 40)
    steps = 160 // width
    rays = bytes(
        round(math.atan((x - 80) / 80) * 256 / math.tau) & 255
        for x in range(steps // 2, 160, steps)
    )
    assert len(set(rays)) == width
    expected = (
        [rays, "paint"] if width == 20 else [rays[::2], "paint", rays[1::2], "paint"]
    )
    wad = Wad(WAD)
    for n in range(1, 10):
        level = Mission(data, wad, n)
        actor, _, x, y, _ = encounter(level)
        tx, ty = level.actors[actor][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) & 255
        c = Camera(data, level, n, sound=True, readiness_refreshes=900)
        g = c.gb
        events = []

        def bearing(_):
            ptr = g.memory[0x40C2] | g.memory[0x40C3] << 8
            events.append(bytes(g.memory[ptr : ptr + 20]))

        try:
            g.hook_register(*linker.BSP, bearing, None)
            g.hook_register(*PROJECT, events.append, "paint")
            c.view(x, y, yaw, VIEW_SHARED)
            start = len(events)
            result = measure(g, ["right", "a"], 120)
            assert result["end_mode"] == 1 and result["frames"] == 120
            assert result["first_yaw_change_ms"] and result["shots"]
            assert not result["overflow"] and g.memory[0xC2FF] == VIEW_SHARED
            # The window may end between bearings or before the last strip pass.
            assert len(events) - start >= len(expected)
            assert (
                events == (expected * (len(events) // len(expected) + 1))[: len(events)]
            ), (width, n, events[:8])
            yield dict(
                width=width,
                mission=n,
                projections=events[start:].count("paint"),
                shots=result["shots"],
                overflow=result["overflow"],
            )
        finally:
            g.stop(save=False)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions when testing the cartridge")
    rows = []
    for width in (20, 40):
        data = (OUT / f"r{width}.gbc").read_bytes()
        # Reuse the controller-only mode cycle, watching our strip projection
        # instead of the cached renderer's successful lookup branch.
        with patch.object(linker, "HIT", PROJECT):
            changes = check_link.check_modes(data)
        for row in missions(data, width):
            print(row, flush=True)
            rows.append(row)
        print(width, changes, sha256(data).hexdigest(), flush=True)
    with (OUT / "check_play.csv").open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
