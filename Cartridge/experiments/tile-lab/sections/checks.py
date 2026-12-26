"""Observe both halves of every decoded pair on the emulated SM83."""

import numpy as np
import struct
import delta
import depth
import strips
from matrix import camera, VIEW_SHARED
from expand import subset, OUT


def verify(data, rows, maps):
    c = camera(data)
    gb = c.gb
    decoded = set()
    failures = []
    expected = dict(zip(rows, maps, strict=True))
    count = [0] * 5

    def see(i):
        count[i] += 1
        if i != 4:
            return
        try:
            key, state, _, payload = depth.snapshot(gb, wide=True)
            decoded.add(key)
            assert rows.get(key) == (state, payload[:-560]), "depth or clips"
            np.testing.assert_array_equal(
                np.frombuffer(payload[-560:], "u1").reshape(2, 14, 20), expected[key]
            )
        except Exception as exc:
            failures.append((delta.snapshot(gb)[0], str(exc)))

    try:
        for i, hook in enumerate(
            [
                depth.ENTRY,
                depth.HIT,
                depth.BSP,
                (249, strips.HIT),
                (249, strips.CHECKED),
            ]
        ):
            gb.hook_register(*hook, see, i)
        for key in rows:
            x, y, yaw = struct.unpack("<HHB", key[:5])
            c.view(x, y, yaw, VIEW_SHARED, opened=(4,) if key[7] else ())
            assert not failures, failures[:1]
            assert key in decoded, (key, count)
        assert count[0] == count[1] == count[3] == count[4] and count[2] == 0
        print("verified", len(decoded), "keys", count, flush=True)
        draws = count[4]
        gb = c.view(1856, 1616, 192, VIEW_SHARED)
        gb.tick(40, True)
        m = gb.memory
        for addr in (0xC500 + 50 * 8, 0xC501 + 50 * 8, 0xC521, 0xC182, 0xC184):
            old = m[addr]
            for value, hit in [((old + 17) % 256, False), (old, True)]:
                count[:] = [0] * 5
                m[addr] = value
                m[0xC1A6] = 1
                gb.tick(24, True)
                assert (
                    count[0] and count[1] == count[3] == count[4] == hit * count[0]
                ), (hex(addr), old, value, count, failures[:1])
                assert count[2] == (not hit) * count[0] and not failures, (
                    addr,
                    count,
                    failures[:1],
                )
        print("guard changes and recovery passed", flush=True)
        return draws
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    import sys

    n = int(sys.argv[1])
    data = (OUT / f"trial{n}.gbc").read_bytes()
    rows, _, maps = subset(n)
    verify(data, rows, maps)
