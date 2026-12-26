"""Check all 280 cells and both planes against the original live geometry."""

from collections import Counter
from hashlib import sha256

import numpy as np
from measure90 import camera, shots, VIEW_SHARED
from precompute import BASE
from shared import SLOTS
from compile_relay import BANKS, DEPTH, EDGES, WALL, PAGE, OUT, checksum
from bench_relay import save
from check_link import check_padding


def planes(m):
    return np.array([m[p : p + 448] for p in (0xD000, 0xD200)], "u1").reshape(2, 14, 32)


def predict(m, rom, counts):
    """Independently index the ROM from unmodified BSP source bytes.

    Include row padding so bad address carries are visible. Reject any
    write to a protected control, HUD tile or disallowed palette.
    """
    out = planes(m)
    ptr = np.array(m[0xD480:0xD4A8], "u1").view("<u2")
    for x, p in enumerate(map(int, ptr)):
        assert 0xA000 <= p <= 0xBFFF - 27
        raw = m[1 if p & 4096 else 3, p : p + 28]
        face = m[0xD4E0 + x]
        material, rem = divmod(m[0xD4A8 + x], 5)
        assert not rem and material < 8
        k = 2 * material + (face >> 7) if face else 16
        bank = BANKS[k] * PAGE
        depth = int(DEPTH[face & 127])
        u = (m[0xD4C0 + x] % 64) // 4
        for y, (a, b) in enumerate(zip(raw[::2], raw[1::2], strict=True)):
            code = a * 16 + b
            if code in WALL and face:
                counts["wall"] += 1
                loc = bank + 0x2000 + 512 * depth + 32 * u + y * 2
            else:
                j = next((i for i, group in enumerate(EDGES) if code in group), None)
                if j is None or (not face and j >= 5):
                    counts["protected"] += 1
                    continue
                counts["edge"] += 1
                loc = bank + 0x1E80 + j * 8 + (depth // 4) * 2
            tile, attr = rom[loc : loc + 2]
            assert (attr & 8, tile) in SLOTS and attr & 7 in (0, 1, 2, 3, 5)
            counts["changed"] += int(tuple(out[:, y, x]) != (tile, attr))
            out[:, y, x] = (tile, attr)
    return out


def verify(name):
    rom = (OUT / (name + ".gbc")).read_bytes()
    assert checksum(bytearray(rom)) == rom
    check_padding(rom)
    offset = 498 * PAGE
    assert rom[offset : offset + 3880] == BASE.read_bytes()[offset : offset + 3880]
    c = camera(rom)
    g = c.gb
    counts = Counter()
    pending = []
    errors = []

    def hook(begin):
        if errors:
            return
        try:
            if begin:
                assert not pending
                pending.append(predict(g.memory, rom, counts))
            else:
                np.testing.assert_array_equal(planes(g.memory), pending.pop())
                counts["passes"] += 1
        except Exception as e:
            errors.append(e)

    try:
        g.hook_register(249, 0x42C3, hook, True)
        g.hook_register(249, 0x42D0, hook, False)
        cases = [s for s in shots()[0] if s.background]
        for s in cases:
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            if errors:
                raise errors[0]
            assert not pending
        assert len(cases) == 123 and counts["passes"] >= len(cases)
        assert (
            counts["wall"] + counts["edge"] + counts["protected"]
            == counts["passes"] * 280
        )
        assert 0 < counts["changed"] <= counts["wall"] + counts["edge"]
    finally:
        g.stop(save=False)
    return dict(build=name, views=len(cases), **counts, sha256=sha256(rom).hexdigest())


if __name__ == "__main__":
    results = [verify(name) for name in ("r20", "r40")]
    assert results[1]["passes"] == results[0]["passes"] * 2
    print(results)
    save("strips", results)
