"""Compare display budgets with either native ray loop and the same sky/clip paths."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import mean
from functools import lru_cache

from bench103 import BEFORE, PIN, OUT
from build101 import WINDOW
from build103 import pace, planes_patch
from frame98 import CASES
from columns102 import save
import kernel103
from verifyqueue98 import check


@lru_cache(maxsize=2)
def geometry(fast):
    rom = BEFORE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    return planes_patch(kernel103.patch(rom, fast_tag=fast))


def trial(spec):
    fast, d, e = spec
    data = pace(geometry(fast), d, e)
    stats = [check(data, r, True, d, e, weapon_window=WINDOW) for r in CASES]
    routes = {item["route"]: item for item in stats}
    return dict(
        kernel="t5" if fast else "t4",
        deadline=d,
        extra=e,
        mean=round(mean(r["fps"] for r in stats[6:]), 5),
        **{r["route"]: r["fps"] for r in stats[6:]},
        primary=round(mean(r["fps"] for r in stats[:6]), 5),
        queued=sum(r["queued"] for r in stats),
        late=sum(r["late_pages"] for r in stats),
        worst=max(r["max_missed"] for r in stats),
        longest_ms=max(r["hold_ms"] for r in stats),
        walkway_ms=routes["walkway-offset"]["hold_ms"],
        ammo_ms=routes["combat-offset"]["first_ammo_ms"],
        primary_ammo_ms=routes["combat"]["first_ammo_ms"],
        sha256=sha256(data).hexdigest(),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    budgets = [(72, 48), (72, 60), (76, 52), (76, 60)] + [
        (d, e) for d in (78, 80, 81, 82) for e in (56, 60)
    ]
    specs = [(fast, d, e) for fast in (False, True) for d, e in budgets]
    # Look for a crossing that retains v102's longest hold on the walkway.
    specs += [
        (True, d, e)
        for d in range(82, 86)
        for e in (58, 59, 60, 61, 62, 64)
        if (d, e) not in budgets
    ]
    with ProcessPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(trial, specs))
    assert any(
        r["sha256"] == sha256((OUT / "both.gbc").read_bytes()).hexdigest() for r in rows
    )
    save(OUT / "budgets.csv", rows)
    print(len(rows), "combinations")
