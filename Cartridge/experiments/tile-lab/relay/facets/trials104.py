"""Measure queue deadlines on v104 without changing the weapon policy."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from statistics import mean

from bench104 import BEFORE, OUT
from build101 import WINDOW
from build104 import link
from columns102 import save
from compile_relay import PAGE, checksum
from frame98 import CASES
from verifyqueue98 import check


@lru_cache(maxsize=1)
def combined():
    image = (OUT / "combined.gbc").read_bytes()
    assert image == link(BEFORE.read_bytes(), "combined")
    return image


def trial(spec):
    deadline, extra = spec
    data = bytearray(combined())
    base = 237 * PAGE
    assert 0 <= extra <= deadline < 144
    data[base + 0x7773] = deadline
    data[base + 0x7781] = extra
    image = checksum(data)
    rows = [
        check(image, route, True, deadline, extra, weapon_window=WINDOW)
        for route in CASES
    ]
    by_route = {r["route"]: r for r in rows}
    return dict(
        deadline=deadline,
        extra=extra,
        mean=round(mean(r["fps"] for r in rows[6:]), 4),
        **{r["route"]: r["fps"] for r in rows[6:]},
        missed=sum(r["missed_blanks"] for r in rows),
        worst=max(r["max_missed"] for r in rows),
        hold=max(r["hold_ms"] for r in rows),
        ammo=by_route["combat-offset"]["first_ammo_ms"],
        primary=round(mean(r["fps"] for r in rows[:6]), 4),
        fire=by_route["combat"]["first_ammo_ms"],
        sha256=sha256(image).hexdigest(),
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cases = [(d, e) for d in (76, 78, 80, 81, 82) for e in (54, 58, 60, 62)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(trial, cases))
    digest = sha256((OUT / "both.gbc").read_bytes()).hexdigest()
    assert sum(r["sha256"] == digest for r in results) == 1
    save(OUT / "budgets.csv", results)
    print(len(results), "timing trials")
