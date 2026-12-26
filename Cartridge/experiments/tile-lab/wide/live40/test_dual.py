"""Exercise actual cartridge instructions, including all 40 subcolumn depths."""

import csv
from collections import Counter
import hashlib
import math
import numpy as np
import matched
from evaluate import motion
from measure_lanes import travel
from dual import (
    BASE,
    OUT,
    ATLAS,
    SLOT,
    link,
    write,
    probe,
    merge,
    variants,
    pixels,
    VIEW_SHARED,
    camera,
)

ROM = OUT / "dual.gbc"


def save(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def verify(buf, sym, slot, cases):
    atlas = np.frombuffer(buf, "u1", 3840, ATLAS).reshape(240, 16)
    shapes = variants(pixels(atlas)).reshape(-1, 8, 8)

    def shape(t, a):
        return shapes[SLOT[a & 8, t] + ((a & 96) >> 5) * 240]

    lut = {}
    for (left_id, right_id), (la, ra), (t, a) in slot.values():
        np.testing.assert_array_equal(shape(t, a)[:, :4], shape(left_id, la)[:, :4])
        np.testing.assert_array_equal(shape(t, a)[:, 4:], shape(right_id, ra)[:, 4:])
        assert a & 7 == la & 7 == ra & 7
        lut[left_id, la, right_id, ra] = (t, a)
    # 40 distinct integer bearings, centred at x = 2, 6, ... 158.
    offsets = [
        round(math.atan((4 * i + 2 - 80) / 80) * 256 / math.tau) & 255
        for i in range(40)
    ]
    assert len(set(offsets)) == 40
    c = camera(bytes(buf))
    g = c.gb
    m = g.memory
    counts = Counter()
    pending = []
    failures = []

    def hook(key):
        if failures:
            return
        try:
            data = np.array([m[i : i + 448] for i in (0xD000, 0xD200)], "u1").reshape(
                2, 14, 32
            )[:, :, :20]
            depth = np.frombuffer(bytes(m[0xC1B8:0xC208]), "<u2")
            if key == "out":
                if m[0xD43F]:
                    assert len(pending) == 1
                    saved = np.array(
                        [m[3, i : i + 448] for i in (0xA300, 0xA500)], "u1"
                    ).reshape(2, 14, 32)[:, :, :20]
                    np.testing.assert_array_equal(saved, pending[0][0])
                    return
                assert len(pending) == 2
                (first, z0), (second, z1) = pending
                pending.clear()
                np.testing.assert_array_equal(depth[::2], z0[::2])
                np.testing.assert_array_equal(depth[1::2], z1[1::2])
                counts["depth_split"] += int(np.sum(z0[::2] != z1[1::2]))
                expected = second.copy()
                for i, j in zip(*np.where(np.any(first != second, axis=0))):
                    counts["disagree"] += 1
                    v = lut.get((*first[:, i, j], *second[:, i, j]))
                    if v is not None:
                        counts["joined"] += 1
                        expected[:, i, j] = v
                np.testing.assert_array_equal(expected, data)
                counts["draws"] += 1
            else:
                i = len(pending)
                assert i < 2 and m[0xD43F] == 1 - i
                assert m[0xD42B:0xD43F] == offsets[i::2]
                if i == 0:
                    assert m[0xCE04] == 0 and not any(m[7, 0xD3C0:0xD3D4])
                np.testing.assert_array_equal(depth[::2], depth[1::2])
                pending.append((data, depth))
        except Exception as err:
            failures.append(err)

    g.hook_register(249, sym["Exit.output"][1], hook, "in")
    g.hook_register(236, 0x7413, hook, "out")
    try:
        for s in cases:
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            if failures:
                raise failures[0]
            assert not pending
    finally:
        g.stop(save=False)
    row = dict(
        counts,
        keys=len(lut),
        cells=280 * counts["draws"],
        sha256=hashlib.sha256(buf).hexdigest(),
    )
    print(row, flush=True)
    assert counts["joined"] and counts["depth_split"]
    save("check", [row])


def visual(cases):
    pc = {
        s.name: matched.pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0]
        for s in cases
    }
    ref, p = matched.capture(BASE, cases, desktop=True)
    sets = []
    scores = []
    for path, tag in [(BASE, "20 live"), (ROM, "40 live")]:
        rows, pose = matched.capture(path, cases)
        assert p == pose
        for key, target in [("pc", pc), ("desktop", ref)]:
            scores.append(dict(target=key, **matched.scores(cases, target, rows, tag)))
        sets.append((tag, rows))
    matched.sheet([*sets, ("Desktop", ref)], OUT / "vis.png", 2)
    save("scores", scores)
    print(scores, flush=True)


def speed():
    def path(tag):
        return BASE if tag == "20" else ROM

    rows = []
    moves = []
    for tag in ("20", "40"):
        rates = list(motion(tag, path))
        rows.extend(rates)
        moves.extend(travel(tag, n, rates, path) for n in ("walk", "stairs"))
    save("timing", rows)
    save("travel", moves)


def run():
    buf, s = link()
    patterns = merge(buf, probe(buf, s))
    write(buf, ROM.name)
    cases = [s for s in matched.shots()[0] if s.background]
    assert len(cases) == 123
    verify(buf, s, patterns, cases)
    visual(cases)
    speed()


if __name__ == "__main__":
    run()
