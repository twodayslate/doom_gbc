"""Verify identical depth and visible surface data, plus cold and warm rejection."""

import struct

import numpy as np

from capture90 import capture
from depth import BSP, ENTRY, HIT, ROM, VIEW_SHARED, apply, camera, samples, snapshot
from measure90 import actor_checks, speed


def check(data, keys, stock):
    rows = {row[0]: row for row in samples(stock)}
    count = [0, 0, 0, 0]
    c = camera(data)
    comparisons = []

    def mark(i):
        count[i] += 1
        if i == 3 and count[0] == count[1]:
            r = snapshot(c.gb)
            comparisons.append(r == rows.get(r[0]))

    try:
        for i, p in enumerate([ENTRY, HIT, BSP, (249, 0x4000)]):
            c.gb.hook_register(*p, mark, i)
        for key in keys:
            x, y, yaw = struct.unpack("<HHB", key[:5])
            opened = (4,) if key[7] != keys[0][7] else ()
            previous = count[1]
            c.view(x, y, yaw, VIEW_SHARED, opened=opened)
            assert (
                count[1] > previous
                and count[0] == count[1] == count[3]
                and not count[2]
            ), (key, count)
        assert comparisons and all(comparisons)
        print(
            "exact depth, materials, step stacks and surface maps",
            len(comparisons),
            "draws",
            len(keys),
            "poses",
        )
        # A change away from the camera must still reject a stale entry.
        gb = c.view(1856, 1616, 192, VIEW_SHARED)
        gb.tick(30, True)
        mem = gb.memory
        for addr in [0xC500 + 8 * 50, 0xC501 + 8 * 50, 0xC521, 0xC182, 0xC197]:
            old = mem[addr]
            for value, hit in [((old + 32) % 256, False), (old, True)]:
                count[:] = [0, 0, 0, 0]
                mem[addr] = value
                mem[0xC1A6] = 1
                gb.tick(20, True)
                assert (
                    count[0] == count[3]
                    and count[0]
                    and count[1] == count[0] * int(hit)
                    and count[2] == count[0] * int(not hit)
                ), (addr, value, count)
        print("reject and recover", 5, "state changes")
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    stock = ROM.read_bytes()
    trial = bytearray(stock)
    states = apply(trial)
    trial[334:336] = bytes(2)
    trial[334:336] = (sum(trial) & 65535).to_bytes(2, "big")
    trial = bytes(trial)
    check(trial, states, stock)
    native = capture(False, stock)
    test = capture(False, trial)
    for key in ["lcd", "src"]:
        np.testing.assert_array_equal(native[key], test[key])
    print("matching backgrounds", len(native["lcd"]))
    # Live enemies act at their own simulation time. Report differences
    # separately, without time-shifting the foreground to force a match.
    a = actor_checks(stock, False)
    b = actor_checks(trial, False)
    print("full-screen differing pixels", (a != b).any(3).sum((1, 2)))
    for name, data in [("v90", stock), ("depth", trial)]:
        print(name, "forced hits", speed(data, 192), "forced misses", speed(data, 216))
