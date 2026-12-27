"""Measure distinct world changes on both sides of all four Hangar doors."""

from hashlib import sha256
import numpy as np

from bench120 import ROMS, OUT
from benchmark_engine import queue_state
from columns102 import save
from measure90 import camera, VIEW_SHARED

POSES = {
    4: ((2292, 496, 0), (2400, 496, 128)),
    76: ((3808, 1972, 64), (3808, 2076, 192)),
    81: ((3808, 2588, 64), (3808, 2692, 192)),
    68: ((3672, 1840, 0), (3784, 1840, 128)),
}
HZ = 4194304 / 70224


def sample(tag, path):
    data = path.read_bytes()
    fingerprint = sha256(data).hexdigest()
    c = camera(data)
    g = c.gb
    m = g.memory
    try:
        for sector, cameras in POSES.items():
            base = 0xC500 + sector * 8
            for x, y, yaw in cameras:
                opened = tuple(i for i in POSES if i != sector)
                c.view(x, y, yaw, VIEW_SHARED, opened=opened, hidden=range(c.m.objects))
                assert m[base + 1] == m[base]
                page = m[0xFF40] & 8
                # Use the background only. Hide hardware sprites in the LCD
                # just for the capture. Never edit the simulated lift height.
                m[0xFF40] &= ~2
                g.tick(1, True)
                previous = g.screen.ndarray[:112, :, :3].copy()
                flips, changes = [], []
                g.button_press("b")
                for n in range(1, 121):
                    if n == 17:
                        g.button_release("b")
                    m[0xFF40] &= ~2
                    g.tick(1, True)
                    assert not queue_state(g)["overflow"]
                    if flips and flips[-1] == n - 1:
                        world = g.screen.ndarray[:112, :, :3]
                        if not np.array_equal(previous, world):
                            changes.append(n - 1)
                        previous = world.copy()
                    if m[0xFF40] & 8 != page:
                        page ^= 8
                        flips.append(n)
                assert (
                    (m[base + 1] - m[base]) % 256 == 8 and changes and flips[-1] < 120
                ), (sector, x, y, m[base + 1], m[base], changes, flips)
                # Include every flip through the last open page, even if its
                # background matches a preceding fractional-height drawing.
                yield dict(
                    build=tag,
                    sha256=fingerprint,
                    sector=sector,
                    x=x,
                    y=y,
                    yaw=yaw,
                    flips=len(flips),
                    changes=len(changes),
                    first_lcd=changes[0] + 1,
                    last_flip=flips[-1],
                    fps=round(HZ * len(changes) / flips[-1], 3),
                    change_flips=" ".join(map(str, changes)),
                )
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    rows = [row for tag, path in ROMS.items() for row in sample(tag, path)]
    save(OUT / "approaches.csv", rows)
