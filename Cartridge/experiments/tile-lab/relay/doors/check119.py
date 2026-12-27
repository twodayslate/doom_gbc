"""Test face anchoring, hardware palettes, sector rays and guarded map returns."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import art119
from build119 import TARGET, OUT, PAGE, checksum, source
import check_grid90
from check118 import reader
import check_projection
import check_rays90
from columns102 import save
from finish116 import BASE, load91, SLOTS_ALL
import primary119
import studio


def projection():
    """At depth 80, moving up six units shifts a panel by exactly eight pixels."""
    check_projection.check_rgb()
    sector = np.array([[0, 96, 2, 2, 255], [0, 0, 2, 2, 192]], "i4")
    wall = np.array([[80, -64, 0, 128, 0, 1], [144, -80, 0, 160, 2, -1]], "i4")
    tex = np.zeros((22, 128, 128, 3), "u1")
    levels = (0, 6, 12, 24, 36, 48, 60, 78, 96, 6, 0)
    poses = [(0, 0, 0, 0, 40)] * len(levels)
    heights = np.tile(sector[:, :2], (len(poses), 1, 1))
    heights[:, 1, 1] = levels
    with TemporaryDirectory() as d, patch.object(studio, "D", Path(d)):
        lib = studio.compile_projection()
    count = 0
    for kind in (9, 19):
        for off in (0, 3):
            sides = np.array(
                [[0, kind, 0, 0, 0, off], [1, 0, 0, 0, 0, 0], [1, 0, 0, 3, 0, 0]], "i4"
            )
            world = sector, sides, wall, tex
            for width in (None, 20, 40, 80, 160):
                masks = studio.render(
                    "test",
                    2,
                    lib,
                    replay=(poses, heights),
                    world=world,
                    width=width,
                    mask=True,
                )
                # Coverage is independent of light. Compare stripes and lenses
                # together with the opaque edge through lift and return.
                assert masks[0, ..., 1].any() and masks[0, ..., 2].any()
                for lift, mask in zip(levels, masks, strict=True):
                    shift = lift * 4 // 3
                    expected = np.zeros_like(mask)
                    if shift < 112:
                        expected[: 112 - shift] = masks[0, shift:]
                    np.testing.assert_array_equal(expected, mask)
                    count += 1
                center = np.nonzero(masks[0, :, :, 2])[0].mean()
                if not off:
                    normal = center
                else:
                    assert abs(center - normal + 4) < 0.01
    return dict(projections=count, widths=5, faces=2, steps=len(levels), offsets=2)


def atlas(rom):
    """Keep new inks off the keycard and the bank-one interactive switch."""
    old = source()
    art119.apply(old)
    assert (
        rom[load91.OFFSET : load91.OFFSET + load91.SIZE]
        == old[load91.OFFSET : load91.OFFSET + load91.SIZE]
    )
    seen = set()
    for narrow in (False, True):
        for u in range(0, 64 if narrow else 128, 8):
            for v in range(0, 128, 8):
                t, a = art119.select(u, v, narrow=narrow)
                assert (a & 8, t) in SLOTS_ALL and not a & 0x90
                assert a & 7 in (2, 4, 7)
                assert a & 15 != 12
                seen.add((t, a))
    # No ordinary wall, corner, split or flat table may use repurposed art.
    for start, span, stride in [(0x4600, 256, 256)] + [
        (p, 251, 256) for p in range(0x6400, 0x8000, 512)
    ]:
        for i in range(BASE + start, BASE + start + span):
            assert not (rom[i + stride] & 8 and rom[i] in (236, 239))
    return dict(door_codes=len(seen), slots=len(set((t, a & 8) for t, a in seen)))


def cycles(rom):
    """Use both sides of each mechanism and let the auto-close finish.

    Seed a fresh camera at use distance. Remove actors so the returning
    leaf cannot stall on a monster. Read the LCD's actual visible map only
    after a flip. The simulation can already be on the next height.
    """
    from measure90 import camera, VIEW_SHARED
    from benchmark_engine import queue_state

    c = camera(rom)
    g = c.gb
    m = g.memory
    poses = {
        4: ((2292, 496, 0), (2400, 496, 128)),
        76: ((3808, 1972, 64), (3808, 2076, 192)),
        81: ((3808, 2588, 64), (3808, 2692, 192)),
        68: ((3672, 1840, 0), (3784, 1840, 128)),
    }

    def visible(page):
        p = 0x9800 + 128 * page
        t, a = (np.array(m[i, p : p + 14 * 32]).reshape(14, 32)[:, :20] for i in (0, 1))
        stripe = (a & 15 == art119.STRIPE[1]) & (t == art119.STRIPE[0])
        lamp = (a & 15 == art119.LAMP[1]) & (t == art119.LAMP[0])
        return int(stripe.sum(axis=0).max()), np.nonzero(stripe)[0], int(lamp.sum())

    try:
        for sector, cameras in poses.items():
            base = 0xC500 + sector * 8
            for x, y, yaw in cameras:
                assert c.m.open[y // 16, x // 16]
                # The view back through the exit can include another stripe
                # on the far door. Isolate one moving leaf for the tile count.
                opened = tuple(other for other in poses if other != sector)
                c.view(x, y, yaw, VIEW_SHARED, opened=opened, hidden=range(c.m.objects))
                page = m[0xFF40] & 8
                assert m[base + 1] == m[base]
                start = visible(page)
                levels = set()
                flips = []
                g.button_press("b")
                for n in range(1, 481):
                    if n == 17:
                        g.button_release("b")
                    g.tick(1, True)
                    assert not queue_state(g)["overflow"]
                    lift = (m[base + 1] - m[base]) % 256
                    levels.add(lift)
                    if page != m[0xFF40] & 8:
                        page ^= 8
                        flips.append((n, *visible(page)))
                # Wait past the final presentation. A previous page can
                # be in flight when gameplay first reaches closed height.
                assert n - flips[-1][0] >= 30
                assert start[2] == flips[-1][3]
                assert (
                    len(levels) >= 6
                    and min(levels) == 0
                    and max(levels) == 8
                    and lift == 0
                )
                moves = [
                    (n, float(rows.mean())) for n, _, rows, _ in flips if rows.size
                ]
                max_bands = max(k for _, k, _, _ in flips)
                if sector == 68:
                    assert (
                        not moves
                        and not start[2]
                        and not any(lamp for *_, lamp in flips)
                    )
                else:
                    assert start[2] and flips[-1][3] and max_bands == 1, (
                        sector,
                        x,
                        y,
                        yaw,
                        start,
                        flips,
                    )
                    rising = [ypos for n, ypos in moves if n < 200]
                    returning = [ypos for n, ypos in moves if n >= 200]
                    assert len(rising) >= 2 and len(returning) >= 2
                    assert max(np.diff(rising)) <= 0 and min(np.diff(returning)) >= 0, (
                        moves
                    )
                yield dict(
                    sector=sector,
                    other_doors="open",
                    x=x,
                    y=y,
                    yaw=yaw,
                    heights=len(levels),
                    flips=len(flips),
                    band_draws=len(moves),
                    max_bands=max_bands,
                    start_lamps=start[2],
                    end_lamps=flips[-1][3],
                    closed_refresh=flips[-1][0],
                )
    finally:
        g.stop(save=False)


def check(name):
    rom = TARGET.read_bytes()
    assert checksum(bytearray(rom)) == rom and len(rom) == 512 * PAGE
    if name == "primary":
        result = [primary119.check(rom)]
    if name == "atlas":
        result = [atlas(rom)]
    if name == "projection":
        result = [projection()]
    if name == "cycles":
        result = list(cycles(rom))
    if name == "native":
        import relay119

        result = [relay119.verify(rom)]
    if name == "modes":
        import banks90

        banks90.controls(rom)
        result = [dict(mode_changes=len(banks90.MODES), launch_shortcuts=2)]
    if name == "split":
        import edge118
        from check117 import split_check
        from relay119 import lookup

        result = [split_check(rom, lookup(rom), edge118.SLOTS)]
    if name == "missions":
        result = list(check_grid90.mission_tests(rom))
    if name == "rays":
        result = [
            check_rays90.exercise(
                rom,
                40,
                phase_addr=0xD6FD,
                fine_path=True,
                read_path=reader,
                bearings=128,
            )
        ]
    print(name, result, flush=True)
    save(
        OUT / f"check-{name}.csv",
        [dict(sha256=sha256(rom).hexdigest(), **row) for row in result],
    )


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(
            pool.map(
                check,
                (
                    "primary",
                    "rays",
                    "missions",
                    "projection",
                    "atlas",
                    "modes",
                    "split",
                    "cycles",
                    "native",
                ),
            )
        )
