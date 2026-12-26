"""Assert native codebook decoding and conservative fallback on v90 delta-only."""

from delta import ENTRY, HIT, OUT, ROM, VIEW_SHARED, camera, poses, project, snapshot
from delta import book, encode
from measure90 import actor_checks
from capture90 import shots

import numpy as np


def compare_sizes(rows):
    # Same count of stored camera positions per bank in both permutations.
    groups = [38, 32, 32, 34, 38, 32, 36, 35, 32, 15]
    assert sum(groups) == len(rows)

    def size(rows):
        size = offset = 0
        for length in groups:
            block = rows[offset : offset + length]
            size += 512 + sum(map(len, encode(block, book(block))))
            offset += length
        return size

    # Direct differences need one bit per cell plus a pair for each change.
    maps = np.asarray(rows)
    differences = (
        560 + 35 * (len(rows) - 1) + 2 * np.count_nonzero(maps[1:] != maps[:-1])
    )
    print(
        "shared neighbor books",
        size(rows),
        "same banks stride 101",
        size([rows[i * 101 % len(rows)] for i in range(len(rows))]),
        "one global book",
        512 + sum(map(len, encode(rows, book(rows)))),
        "chained differences",
        differences,
    )


def verify(data):
    keys = poses(ROM.read_bytes())
    rows = project(keys)
    compare_sizes(rows)
    maps = np.array(rows, "<u2").view("u1").reshape(-1, 14, 20, 2)
    target = dict(zip(keys, maps.transpose(0, 3, 1, 2), strict=True))
    decoded = set()
    bad = []
    c = camera(data)
    gb = c.gb

    def read(_):
        key = snapshot(gb)
        r = gb.memory
        raw = np.array([r[a : a + 448] for a in (0xD000, 0xD200)], "u1")
        image = raw.reshape(2, 14, 32)[:, :, :20]
        if key not in target or not np.array_equal(image, target[key]):
            bad.append(key[0])
        decoded.add(key)

    counts = [0, 0]

    def count(i):
        counts[i] += 1

    # Inspect the WRAM map just after the decoder returns, before controls.
    gb.hook_register(249, 0x5051, read, None)
    for i, addr in enumerate((ENTRY, HIT)):
        gb.hook_register(249, addr, count, i)
    door = next(s.opened for s in shots()[0] if s.name == "door-open")
    try:
        for (x, y, yaw, zone, eye), state in keys:
            c.view(x, y, yaw, VIEW_SHARED, opened=door if state[9] else ())
        print("decoded", len(decoded), "of", len(target), "bad", len(bad))
        assert not bad, bad[:3]
        assert decoded == target.keys(), [k[0] for k in target.keys() - decoded]
        c.view(1856, 1616, 192, VIEW_SHARED)
        gb.tick(40, True)
        r = gb.memory
        for addr in [0xC500 + 8 * 50, 0xC501 + 8 * 50, 0xC521, 0xC182]:
            original = r[addr]
            for value in [(original + 17) % 256, original]:
                r[addr] = value
                counts[:] = [0, 0]
                r[0xC1A6] = 1
                gb.tick(20, True)
                assert counts[0] and counts[1] == counts[0] * (value == original), (
                    hex(addr),
                    counts,
                )
    finally:
        gb.stop(save=False)
    np.testing.assert_array_equal(
        actor_checks(ROM.read_bytes(), True), actor_checks(data, False)
    )
    print("off-camera and door guards passed, 21 full actor/HUD frames identical")


if __name__ == "__main__":
    verify((OUT / "delta-only.gbc").read_bytes())
