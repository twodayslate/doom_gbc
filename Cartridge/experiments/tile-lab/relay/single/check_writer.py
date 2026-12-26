"""Compare every live tile with the established overlay writer, given identical strips.

Only this assertion harness expands the codebook into a standalone reference
cartridge and suppresses camera matches. The timed cartridges stay untouched.
"""

from collections import Counter
from hashlib import sha256

import expand
import linker
import numpy as np
from build_single import assembly, build, OUT
from check_relay import planes
from compare_single import shift
import compile_relay as relay
from measure90 import camera, shots, VIEW_SHARED
from replay_relay import save


def reference(data):
    # Only the 4,096 source strips change in the existing reference writer.
    # Reuse its original map conversion, edges, masking and geometry.
    bank = 450 * relay.PAGE
    index = np.frombuffer(data, "u1", 4096, bank + 0x1000)
    library = np.frombuffer(data, "u1", 8192, bank + 0x2000).reshape(256, 32)
    strips = library[index].reshape(16, 8192)
    old = bytearray((relay.OUT / "r20.gbc").read_bytes())
    for b, layer in zip(relay.BANKS[:16], strips, strict=True):
        pos = b * relay.PAGE + 8192
        old[pos : pos + 8192] = layer.tobytes()
    return relay.checksum(old)


def observe(data, poses, new):
    c = camera(data)
    g = c.gb
    m = g.memory
    writes = []
    counts = Counter()

    def read(_):
        writes.append(planes(m)[:, :, :20].copy())

    def count(tag):
        counts[tag] += 1

    try:
        if new:
            m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
            sym = assembly()[1]
            for name in ("Writer", "Pack", "Writer.next"):
                g.hook_register(249, sym[name][1], count, name)
            g.hook_register(249, sym["Writer.done"][1], read, None)
            g.hook_register(*linker.BSP, count, "bsp")
            g.hook_register(*linker.HIT, count, "hit")
        else:
            g.hook_register(249, 0x42D0, read, None)
        for s in poses:
            n = len(writes)
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            assert len(writes) > n
        if new:
            assert counts["hit"] == 0
            assert counts["Writer"] == counts["Pack"] == counts["bsp"] == len(writes)
            assert counts["Writer.next"] == len(writes) * 20
        return np.stack(writes)
    finally:
        g.stop(save=False)


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions when testing")
    data = (OUT / "single.gbc").read_bytes()
    assert build() == data
    original = reference(data)
    fixed = [s for s in shots()[0] if s.background]
    results = []
    for group, poses in [("inspection", fixed), ("rotated", list(shift(fixed)))]:
        expected = observe(original, poses, False)
        actual = observe(data, poses, True)
        np.testing.assert_array_equal(expected, actual)
        n = len(actual)
        row = dict(
            group=group,
            views=len(poses),
            draws=n,
            bsp=n,
            columns=20 * n,
            cells=280 * n,
            differing_bytes=int(np.count_nonzero(expected != actual)),
            sha256=sha256(data).hexdigest(),
        )
        print(row, flush=True)
        results.append(row)
    save(OUT / "writer-check.csv", results)


if __name__ == "__main__":
    run()
