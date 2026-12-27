"""Exercise all menu-selectable views using only the controller."""

from hashlib import sha256
from io import BytesIO

from pyboy import PyBoy

from bench106 import BEFORE, OUT, check_layout
from columns102 import save
from frame98 import HOOKS
from compare_single import queue_state

PLAY, MAP = 1, 2
MODE, QUALITY, PENDING = 0xC1A4, 0xC2FF, 0xC28A


def run(data):
    g = PyBoy(BytesIO(data), window="null", sound_emulated=True, cgb=True)
    try:
        g.set_emulation_speed(0)
        g.tick(240, True)
        m = g.memory

        def tap(key, refreshes):
            g.button(key, delay=9)
            g.tick(refreshes, True)

        tap("start", 249)
        flips = []
        for kind in ("flip", "flip2"):
            g.hook_register(*HOOKS[kind], lambda _: flips.append(m[0xFF44]), kind)
        for i in range(9):
            view = (9, 7, 5)[i % 3]
            assert m[MODE] == PLAY and m[QUALITY] == view
            flips.clear()
            # Different phases of the queue. Shoot on the second pass.
            g.button("right" if i < 6 else "left", delay=42 + i)
            if 3 <= i < 6:
                g.button("a", delay=42 + i)
            g.tick(42 + i, True)
            assert flips and all(144 <= line <= 153 for line in flips)
            assert not queue_state(g)["overflow"]
            row = dict(
                step=i + 1,
                view=view,
                flips=len(flips),
                pending=m[PENDING],
                max_ly=max(flips),
            )
            tap("start", 120)
            assert m[MODE] == MAP and not m[PENDING]
            tap("a", 48)
            assert m[MODE] == MAP and not m[PENDING]
            tap("start", 150)
            assert (
                m[MODE] == PLAY
                and m[QUALITY] == (7, 5, 9)[i % 3]
                and not queue_state(g)["overflow"]
            )
            yield dict(**row, resumed=m[QUALITY])
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    after = (OUT / "both.gbc").read_bytes()
    check_layout(after)
    rows = []
    for label, data in (("before", BEFORE.read_bytes()), ("after", after)):
        digest = sha256(data).hexdigest()
        for row in run(data):
            print(label, row)
            rows.append(dict(build=label, **row, sha256=digest))
    save(OUT / "resume.csv", rows)
