"""Measure the scheduling sweep on twelve native gameplay paths."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import mean
from unittest.mock import patch

import frame98 as f
from bench106 import BEFORE, OUT
from build106 import parts
from columns102 import save
from compile_relay import PAGE, checksum


def stats(data, route):
    # Count refresh boundaries from the queuing branch to the LCDC write.
    # The final page can still be pending at the end of the input sequence.
    points = {"queue": (238, 0x7790), "flip": (244, 0x776B), "flip2": (244, 0x77E6)}
    with patch.object(f, "HOOKS", points):
        events, row = f.collect(data, route)
    assert row["end_mode"] == 1 and not row["overflow"]
    pending = None
    delays = []
    for tag, t, line in events:
        if tag == "queue":
            assert pending is None
            pending = t, line
        elif pending is not None:
            assert 144 <= line <= 153
            elapsed = t - pending[0] - 912 * (line - pending[1])
            skipped = round(elapsed / (154 * 912))
            assert skipped >= 0 and abs(elapsed - skipped * 154 * 912) < 912
            delays.append(skipped)
            pending = None
    return row, delays


def run(args):
    pilot, spec = args
    r, v, c, h, d, e = spec
    data = parts(BEFORE.read_bytes(), r and not pilot, v, c, h, d, e)
    if pilot and r:
        # Rejected short guard. Bit 0 alone cannot preserve noncached
        # redraw behavior. Never link this policy into a playable build.
        off = 237 * PAGE + 0x7766
        assert data[off : off + 3] == bytes.fromhex("b7 20 32")
        trial = bytearray(data)
        trial[off : off + 3] = bytes.fromhex("1f 38 32")
        data = checksum(trial)
    results = {}
    lost = []
    visible = []
    holds = []
    for route in f.CASES:
        row, delay = stats(data, route)
        results[route] = row["world_fps"]
        lost.extend(delay)
        visible.append(row["LCD_fps"])
        holds.append(row["longest_hold_ms"])
        if route == "walkway":
            w = sum(delay)
        if route == "combat-offset":
            ammo = row["first_ammo_drop_ms"]
    rates = list(results.values())
    return dict(
        spec=f"r{r}v{v}c{c}h{h}d{d}e{e}",
        grid=round(mean(rates[6:]), 4),
        primary=round(mean(rates[:6]), 4),
        lcd=round(mean(visible), 4),
        late=sum(lost),
        worst=max(lost),
        walkmiss=w,
        ammo=ammo,
        hold=max(holds),
        **results,
        sha256=sha256(data).hexdigest(),
    )


def groups():
    yield (
        "pilot2",
        [(0, 0, c, h, 104, 52) for c in (1, 2, 3, 6, 7) for h in (110, 126)]
        + [
            (1, v, c, h, 104, 52)
            for v in (0, 76, 98, 108)
            for c, h in [(0, 121), (3, 112), (3, 126), (7, 118)]
        ],
    )
    yield (
        "scan",
        [
            (1, 106, 2, h, d, e)
            for h in (94, 106, 116, 126)
            for d, e in ((96, 52), (104, 52), (116, 52), (118, 64), (104, 42))
        ]
        + [
            (1, v, c, h, 104, 52)
            for v in (88, 112, 120)
            for c, h in ((0, 121), (2, 102), (3, 112), (6, 117))
        ]
        + [
            (1, 0, 0, 121, 104, 52),
            (1, 108, 3, 126, 104, 52),
            (1, 108, 3, 112, 104, 52),
        ],
    )
    yield (
        "tune",
        [
            (1, v, 3, h, 104, 52)
            for v in (92, 100, 108, 112, 116)
            for h in (108, 116, 120, 124, 128)
        ]
        + [
            (1, 108, 3, h, d, e)
            for d, e in ((96, 52), (100, 52), (106, 52), (104, 56), (110, 60))
            for h in (112, 126)
        ]
        + [(0, 0, 0, 121, 104, 52), (0, 108, 0, 121, 104, 52)],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for native tests")
    with ProcessPoolExecutor(5) as pool:
        for name, specs in groups():
            rows = list(pool.map(run, [(name == "pilot2", s) for s in specs]))
            save(OUT / f"{name}.csv", rows)
            print(name, len(rows), flush=True)
