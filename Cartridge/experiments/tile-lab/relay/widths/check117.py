"""Check actual ray records, both foreground depth lanes and every tile reduction."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256

import check_fold90 as fold
import check_grid90 as grid
import check_rays90 as rays
import mix117
import numpy as np
from build117 import BEFORE, OUT, PAGE, WIDTHS, assembly, link
from columns102 import save


def reference(rom):
    ink, bank, tile, flip, _ = mix117.library(rom)
    codes = mix117.representatives(ink)[1]
    valid = np.full(65536, -1, "i4")
    for i, p in enumerate(mix117.RAMPS):
        attr = bank | p | (flip << 5)
        safe = (ink.max((1, 2)) < 3) | (p != 3)
        valid[(attr * 256 + tile)[safe]] = 8 * i + codes[safe]
    pair = mix117.tables(rom)
    ids = np.frombuffer(pair[0x6000], "u1").astype("i4")
    attrs = np.frombuffer(pair[0x7000], "u1").astype("i4")
    output = ids + 256 * attrs
    left, right = np.indices((48, 48))
    index = left * 64 + right
    pal = np.repeat(mix117.RAMPS, 8)
    actual = attrs[index] & 7
    assert (valid[output[index]] >= 0).all()
    assert ((pal[left] == actual) | (pal[right] == actual)).all()
    assert ((actual == 6) == ((pal[left] == 6) | (pal[right] == 6))).all()
    return valid, output


def split_check(rom, lookup=None, corners=()):
    """Rebuild both packed planes from the two unmerged ray batches."""
    import expand
    import split117
    from measure90 import VIEW_SHARED, camera, shots

    if lookup is None:
        lookup = split117.tables(BEFORE.read_bytes())
    rises = np.frombuffer(lookup[110, 0x5A00], "u1")
    base = np.frombuffer(lookup[110, 0x5B00], "u1") - 0x5C
    edges = np.frombuffer(lookup[110, 0x5C00], "u1").reshape(-1, 256)
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    c = camera(rom)
    g = c.gb
    m = g.memory
    events = []

    usage = []

    def writer(_):
        planes = np.array(m[0xD000:0xD400], "u1").reshape(2, 16, 32)[:, :14, :20]
        count = np.count_nonzero(np.isin(planes[0], corners) & ((planes[1] & 8) != 0))
        usage.append(int(count))

    def record(entry):
        planes = np.array(m[0xD000:0xD400], "u1").reshape(2, 16, 32)[:, :14, :20]
        depth = np.array(m[0xC1B8:0xC208], "u1").reshape(20, 4)
        events.append((entry, m[0xD6FD], planes, depth))

    _, sym = assembly(40, True)

    def normalized(plane):
        tag = plane[0].copy()
        split = tag == 142
        tag[split] = rises[plane[1][split]]
        return tag

    changes = draws = 0
    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        if corners:
            g.hook_register(236, 0x7410, writer, None)
        for label, enter in [("Combine", True), ("Combine.exit", False)]:
            g.hook_register(110, sym[label][1], record, enter)
        for s in cases:
            events.clear()
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            assert len(events) == 8
            for i in (0, 4):
                seq = events[i : i + 4]
                assert [(entry, j) for entry, j, *_ in seq] == [
                    (True, 0),
                    (False, 0),
                    (True, 1),
                    (False, 1),
                ]
                left, unmodified, right, result = [e[2] for e in seq]
                np.testing.assert_array_equal(left, unmodified)
                a, b = normalized(left), normalized(right)
                out = edges[base[a], b]
                merged = right.copy()
                mask = out != 0
                merged[0, mask] = 142
                merged[1, mask] = out[mask]
                np.testing.assert_array_equal(merged, result)
                depth = seq[2][3].copy()
                depth[:, :2] = seq[0][3][:, :2]
                np.testing.assert_array_equal(depth, seq[3][3])
                draws += 1
                changes += int(mask.sum())
    finally:
        g.stop(save=False)
    assert 0 < changes < 280 * draws
    extra = {}
    if corners:
        assert len(usage) == draws and sum(usage) > 0
        extra = dict(corner_cells=sum(usage), corner_draws=sum(n > 0 for n in usage))
    return dict(
        **extra,
        poses=len(cases),
        draws=draws,
        cells=280 * draws,
        joins=changes,
        bypasses=280 * draws - changes,
        depth_lanes=draws * 40,
    )


def verify(name):
    split = name == "split40"
    width = 40 if split else int(name[1:])
    old = BEFORE.read_bytes()
    path = OUT / f"{name}.gbc"
    rom = path.read_bytes()
    assert link(old, width, split) == rom
    assert rom[25 * PAGE : 109 * PAGE + 0x5480] == old[25 * PAGE : 109 * PAGE + 0x5480]
    assert (
        rom[109 * PAGE + 0x7D40 : 111 * PAGE] == old[109 * PAGE + 0x7D40 : 111 * PAGE]
    )
    info = dict(build=name, width=width, sha256=sha256(rom).hexdigest())
    results = {}
    for key, call in [
        ("rays", lambda: rays.exercise(rom, width, phase_addr=0xD6FD, fine_path=True)),
        (
            "split" if split else "fold",
            lambda: split_check(rom)
            if split
            else fold.exercise(
                rom,
                width,
                phase_addr=0xD6FD,
                fold_bank=110,
                assemble=assembly,
                tables=reference,
            ),
        ),
        ("missions", lambda: list(grid.mission_tests(rom))),
    ]:
        data = call()
        results[key] = [
            dict(**info, **x) for x in (data if isinstance(data, list) else [data])
        ]
        print(width, key, data, flush=True)
    assert path.read_bytes() == rom
    return results


def run():
    with ProcessPoolExecutor(3) as pool:
        results = list(pool.map(verify, [*(f"w{w}" for w in WIDTHS), "split40"]))
    for task in ("rays", "split", "fold", "missions"):
        save(
            OUT / f"check-{task}.csv", [row for r in results for row in r.get(task, [])]
        )
    save(
        OUT / "check-coverage.csv",
        [grid.verify_all((OUT / "split40.gbc").read_bytes())],
    )


if __name__ == "__main__":
    run()
