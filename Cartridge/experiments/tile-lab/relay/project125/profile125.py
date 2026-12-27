"""Attribute projection cycles on 123 fixed views. No hooks during FPS tests."""

from collections import Counter
from hashlib import sha256

import build124
import expand
from build125 import OUT, PIN, TARGET
from columns102 import save
from measure90 import VIEW_SHARED, camera, shots


def sample(rom, after, *, ray_pc=None):
    c = camera(rom)
    gb = c.gb
    m = gb.memory
    current = None
    start = 0
    counts = Counter()
    cycles = Counter()
    terminal = Counter()
    pairs = []

    def enter(stage):
        nonlocal current, start
        now = gb._cycles()
        if current is not None:
            cycles[current] += now - start
        current = stage
        start = now
        if stage is None:
            return
        counts[stage] += 1
        if stage == "setup":
            pairs.append([])
        if stage == "init":
            ray = bytes(m[0xD700 : 0xD704 + m[0xFF9C]])
            pairs[-1].append((ray, m[0xFF9D] if ray[-1] == 253 else None))
        if stage == "terminal":
            terminal[m[0xFFAF]] += 1

    if ray_pc is None:
        ray_pc = 0x40CD if after else 0x40D1
    stages = {
        0x4098: "setup",
        0x40AC: "column",
        ray_pc: "ray",
        0x418D: "init",
        0x419F: "crossing",
        0x41DD if after else 0x41EC: "ceiling",
        0x4214: "floor",
        0x426F: "terminal",
        0x446E: "publish",
        0x4503: None,
    }
    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        for pc, stage in stages.items():
            gb.hook_register(115, pc, enter, stage)
        for shot in shots()[0]:
            if shot.background:
                x, y, yaw = shot.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=shot.opened)
    finally:
        gb.stop(save=False)
    assert len(pairs) == 492 and all(len(r) == 20 for r in pairs)
    assert current is None and counts["column"] == counts["publish"] == 9840
    assert set(cycles) == set(counts)
    counts["projection"] = 246
    cycles["projection"] = sum(cycles.values())
    return counts, cycles, pairs, terminal


def run():
    a, b = build124.TARGET.read_bytes(), TARGET.read_bytes()
    assert sha256(a).hexdigest() == PIN
    prev, t, old, old_ends = sample(a, False)
    counts, u, new, ends = sample(b, True)
    assert prev == counts and old == new and ends == old_ends
    rows = [
        dict(
            stage=name,
            entries=counts[name],
            draws=246,
            before=round(t[name] / 246, 2),
            after=round(u[name] / 246, 2),
            saved=round((t[name] - u[name]) / 246, 2),
            percent=round(100 * (1 - u[name] / t[name]), 3),
        )
        for name in counts
    ]
    save(OUT / "profile.csv", rows)
    pairs = [
        (x, y)
        for left, right in zip(new[::2], new[1::2], strict=True)
        for x, y in zip(left, right, strict=True)
    ]
    save(
        OUT / "pairs.csv",
        [
            dict(
                sha256=sha256(b).hexdigest(),
                rays=counts["ray"],
                pairs=len(pairs),
                equal_sectors=sum(
                    (x[0][3::4], x[1]) == (y[0][3::4], y[1]) for x, y in pairs
                ),
                identical=sum(x == y for x, y in pairs),
            )
        ],
    )
    print(rows[-1], flush=True)


if __name__ == "__main__":
    run()
