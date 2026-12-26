"""Check the live codebook and depth together at every stored pose."""

import numpy as np

import delta
import depth
from capture90 import capture
from measure90 import actor_checks
from paired import OUT, records, apply, camera, VIEW_SHARED


def verify(data, keys):
    c = camera(data)
    gb = c.gb
    rows = records()
    expected = dict(zip(keys, delta.project(keys), strict=True))
    count = [0] * 5
    decoded = set()
    matched = []

    def mark(i):
        count[i] += 1
        if i == 4:
            key, state, _, payload = depth.snapshot(gb)
            raw = payload[-560:]
            tiles = np.frombuffer(raw, "u1").reshape(2, 280).astype("i4")
            pose = delta.snapshot(gb)
            ok = rows.get(key) == (state, payload[:-560]) and np.array_equal(
                tiles[0] + 256 * tiles[1], expected.get(pose)
            )
            matched.append(ok)
            decoded.add(pose)

    try:
        for i, p in enumerate(
            [depth.ENTRY, depth.HIT, depth.BSP, (249, delta.HIT), (249, 0x5051)]
        ):
            gb.hook_register(*p, mark, i)
        for (x, y, yaw, zone, eye), state in keys:
            c.view(x, y, yaw, VIEW_SHARED, opened=(4,) if state[9] else ())
        print(
            "verified",
            len(decoded),
            "distinct keys",
            sum(matched),
            "of",
            len(matched),
            "draws",
            count,
            flush=True,
        )
        assert decoded == expected.keys() and all(matched)
        assert count[0] == count[1] == count[3] == count[4] and not count[2]
        c.view(1856, 1616, 192, VIEW_SHARED)
        gb.tick(40, True)
        mem = gb.memory
        for addr in [0xC500 + 8 * 50, 0xC501 + 8 * 50, 0xC521, 0xC182]:
            old = mem[addr]
            for value, hit in [((old + 17) % 256, False), (old, True)]:
                count[:] = [0] * 5
                mem[addr] = value
                mem[0xC1A6] = 1
                gb.tick(20, True)
                assert (
                    count[0]
                    and count[1] == count[3] == count[4] == count[0] * int(hit)
                    and count[2] == count[0] * int(not hit)
                ), (addr, value, count)
        print("guard changes and recovery passed")
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    base = (OUT / "C.gbc").read_bytes()
    trial = bytearray(base)
    apply(trial)
    trial[334:336] = bytes(2)
    trial[334:336] = (sum(trial) & 65535).to_bytes(2, "big")
    trial = bytes(trial)
    verify(trial, delta.poses(depth.ROM.read_bytes()))
    ref = np.load(OUT / "C.npz")
    observed = capture(False, trial)
    np.testing.assert_array_equal(observed["lcd"], ref["lcd"])
    print("identical backgrounds", len(ref["lcd"]))
    actors = actor_checks(trial, False)
    print("full-screen differing pixels", (actors != ref["actor"]).any(3).sum((1, 2)))
