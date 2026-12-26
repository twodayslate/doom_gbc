"""Compare the in-bank Relay writer against the original using identical rays."""

from hashlib import sha256

import numpy as np
import build_single
import expand
from check_relay import planes
from compare_single import shift
from measure90 import VIEW_SHARED, camera, shots
from build_grid90 import build, local_writer, TARGET, save


def capture(data, hook, cases):
    cam = camera(data)
    g = cam.gb
    m = g.memory
    writes = []

    def on_complete(_):
        writes.append(planes(m)[:, :, :20].copy())

    try:
        g.hook_register(*hook, on_complete, None)
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        for case in cases:
            count = len(writes)
            x, y, yaw = case.camera[:3]
            cam.view(x - cam.m.ox, cam.m.oy - y, yaw, VIEW_SHARED, opened=case.opened)
            assert len(writes) > count
        return np.stack(writes)
    finally:
        g.stop(save=False)


def main():
    assert __debug__
    old, _ = build(local=False)
    new = TARGET.read_bytes()
    assert build()[0] == new
    fixed = [s for s in shots()[0] if s.background]
    output = []
    for name, cases in (("inspection", fixed), ("rotated", list(shift(fixed)))):
        a = capture(old, (249, build_single.assembly()[1]["Writer.done"][1]), cases)
        b = capture(new, (118, local_writer()[1]["Writer.done"]), cases)
        np.testing.assert_array_equal(a, b)
        output.append(
            dict(
                group=name,
                poses=len(cases),
                draws=len(a),
                cells=a.size // 2,
                differing_bytes=int(np.count_nonzero(a != b)),
                sha256=sha256(new).hexdigest(),
            )
        )
        print(output[-1], flush=True)
    save("check-writer", output)


if __name__ == "__main__":
    main()
