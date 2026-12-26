"""Collect the native Shared Tiles maps before switches, actors and the HUD."""

import hashlib
import struct
from pathlib import Path

import depth
import numpy as np
import trial
import window
from measure90 import VIEW_SHARED, camera

OUT = Path("build/shared-v90/flash")
LIVE = Path("build/shared-v90/sections/live.gbc")
LIVE_SHA = "3c8c8c20b8a379973debb48ed0745754bc97ca2a0158509e88cd0f805e796558"


def collect(rows):
    """Return tile and attribute planes and the neutral ramp in directory order."""
    data = LIVE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == LIVE_SHA
    # The LUT starts immediately after the RET from draw_shared_tiles.
    base = 249 * 16384 + 0x3B
    assert data[base - 1] == 0xC9
    lookup = np.frombuffer(data, "u1", 6144, base).reshape(2, 12, 256)
    c = camera(data)
    m = c.gb.memory
    maps = np.empty((len(rows), 2, 14, 20), "u1")
    lights = np.empty(len(rows), "u1")
    pending = []
    failures = []
    count = 0

    def observe(after):
        nonlocal count
        try:
            if not after:
                # Check the emitted planes independently against the native
                # material table, including the two input flip flags.
                tiles, attrs = np.array(
                    [m[a : a + 448] for a in (0xD000, 0xD200)], "u1"
                ).reshape(2, 14, 32)[:, :, :20]
                page = attrs & 15
                assert (page % 8 <= 5).all()
                expected = lookup[:, page - 2 * (page >= 8), tiles]
                expected[1] ^= attrs & 96
                pending.append(expected)
                return
            key, state, light, payload = depth.snapshot(c.gb, wide=True)
            assert key == target and rows[key] == (state, payload[:-560])
            assert window.read_origin(c.gb) == window.origin(x, y)
            sector_light = m[0xC500 + key[5] * 8 + 7] & 3
            assert light == (0, 0, 2, 1)[sector_light]
            frame = np.frombuffer(payload[-560:], "u1").reshape(2, 14, 20)
            np.testing.assert_array_equal(frame, pending.pop())
            if count:
                np.testing.assert_array_equal(frame, maps[i])
                assert light == lights[i]
            maps[i], lights[i] = frame, light
            count += 1
        except (AssertionError, IndexError, KeyError, ValueError) as exc:
            failures.append(exc)

    draws = 0
    try:
        c.gb.hook_register(249, 0x4000, observe, False)
        c.gb.hook_register(249, 0x403A, observe, True)
        for i, target in enumerate(rows):
            x, y, yaw = struct.unpack("<HHB", target[:5])
            count = 0
            c.view(x, y, yaw, VIEW_SHARED, opened=(4,) if target[7] else ())
            if failures:
                raise failures[0]
            assert count and not pending, (i, target)
            draws += count
    finally:
        c.gb.stop(save=False)
    print("verified", draws, "native draws at", len(rows), "poses", flush=True)
    return maps, lights


if __name__ == "__main__":
    rows, _ = trial.expanded()
    maps, lights = collect(rows)
    OUT.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(OUT / "live.npz", maps=maps, lights=lights)
