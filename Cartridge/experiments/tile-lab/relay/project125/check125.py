"""Compare the linked v125 projection and public interfaces with v124."""

import sys
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

import bands124
import build124
import check121
import check124
import end125
import ray125
import verify110
from build125 import OUT, PIN, TARGET
from compile_relay import PAGE


def preserved(rom):
    with patch.object(check124, "OUT", OUT):
        stats = check124.preserved(rom)
    old = build124.TARGET.read_bytes()
    assert sha256(old).hexdigest() == PIN
    changes = [
        bank
        for bank in range(512)
        if rom[bank * PAGE : (bank + 1) * PAGE] != old[bank * PAGE : (bank + 1) * PAGE]
    ]
    assert (
        changes == [0, 20, 115]
        and rom[:0x14E] + rom[0x150:PAGE] == old[:0x14E] + old[0x150:PAGE]
    )
    return dict(map_hash=stats["map_hash"], baseline=PIN, changed_banks="20 115")


def projection(rom):
    """Check both passes including clips, depth, materials and all 28 band values."""
    baseline = build124.TARGET.read_bytes()
    a, t = bands124._sample(baseline)
    b, u = bands124._sample(rom)
    for i, (x, y) in enumerate(zip(a, b, strict=True)):
        assert x == y, (i, [k for k in x[0] if x[0][k] != y[0][k]])
    assert len(a) == 492 and sum(u) < sum(t)
    return dict(
        passes=len(a),
        draws=len(t),
        bands=len(a) * 560,
        changed=0,
        before_mean=round(sum(t) / len(t), 2),
        after_mean=round(sum(u) / len(u), 2),
        faster=sum(x > y for x, y in zip(t, u, strict=True)),
        slower=sum(x < y for x, y in zip(t, u, strict=True)),
    )


def phases(rom):
    """Include the single pass used when a door is moving."""
    from collections import Counter

    import bench121

    counts = Counter()
    errors = []
    c = bench121.base.grid.camera(rom)
    gb = c.gb
    m = gb.memory

    def capture(_):
        if m[0xD600] != 0x7D or m[0xD602] != 20:
            return
        phase = m[0xD6FD]
        if phase not in (0, 1, 2):
            errors.append(phase)
            return
        counts[phase] += 1
        start = 19 * PAGE + (0x4600, 0x4628, 0x46C0)[phase]
        if (
            bytes(m[0xD42B:0xD43F]) != rom[start : start + 20]
            or m[0xD621] != 0x7D + phase
        ):
            errors.append(phase)

    gb.hook_register(115, 0x4098, capture, None)
    # poses owns the camera shutdown, including the failure path.
    with patch.object(bench121.base.grid, "camera", lambda _: c):
        n = sum(1 for _ in bench121.poses(rom, "phase", False))
    assert n == 16 and not errors and counts[0] == counts[1] > 0 and counts[2] > 0
    return dict(
        approaches=n, left=counts[0], right=counts[1], single=counts[2], changed=0
    )


def mask(rom):
    return {
        name.replace("_v124_", "_v125_"): value
        for name, value in check124.mask(rom).items()
    }


def transitions(rom):
    cases = list(verify110.cases())
    a = verify110.draw(build124.TARGET.read_bytes(), cases)
    b = verify110.draw(rom, cases)
    assert a == b
    return dict(cases=len(cases), changed=0)


# The new WRAM entry and the ascending-ceiling path replace the implementations
# that the v124 angular and band checks reconstructed from v123.
VERIFY = {
    name: fn for name, fn in check124.VERIFY.items() if name not in ("angles", "bands")
}
VERIFY.update(
    preserved=preserved,
    phases=phases,
    mask=mask,
    ray=ray125.verify,
    wall=end125.verify,
    bands=projection,
    transitions=transitions,
)


def check(name):
    with patch.multiple(check121, TARGET=TARGET, OUT=OUT, VERIFY=VERIFY):
        check121.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(check, sys.argv[1:] or (*check121.TESTS, *VERIFY)))
