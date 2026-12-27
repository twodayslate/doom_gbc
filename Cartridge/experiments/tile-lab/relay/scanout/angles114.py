"""Compare the finalists on starting angles outside the tuning routes."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

from columns102 import save
from frame98 import CASES, ROUTES
from vblank113 import run as switches
from trials114 import queue, previous
from build114 import parts, BASELINE, OUT, SELECT

FINALISTS = {
    "before": ("", *BASELINE),
    "early": ("wrgsc", 112, 88, 110, 104, 100, 115),
    "late": ("wrgsc", 112, 88, 110, 104, 110, 120),
    "peak": ("wrgsc", 114, 88, 110, 104, 110, 118),
}


def sample(task):
    label, delta = task
    spec = FINALISTS[label]
    rom = parts(previous(), *spec)
    digest = sha256(rom).hexdigest()
    rows = []
    for route in CASES:
        (x, y, a), keys, n = ROUTES[route]
        with patch.dict(ROUTES, {route: ((x, y, (a + delta) & 255), keys, n)}):
            try:
                item = queue(rom, route, *spec)
            except AssertionError as err:
                if label != "before" or route != "walkway" or delta != 6:
                    raise
                detail = err.args[0]
                assert detail[:3] == (route, "flip", 491) and detail[3].args == (0,)
                failure = switches(rom, route)
                assert failure["late"] and failure["first_late"] == 491
                save(
                    OUT / "angles-failed.csv",
                    [dict(build=label, delta=delta, **failure)],
                )
                continue
        rows.append(dict(build=label, delta=delta, **item, sha256=digest))
    print(label, delta, flush=True)
    return rows


if __name__ == "__main__":
    assert FINALISTS["early"] == SELECT
    with ProcessPoolExecutor(6) as pool:
        records = list(
            pool.map(
                sample, [(name, d) for name in FINALISTS for d in (-9, -6, -3, 3, 6, 9)]
            )
        )
    save(OUT / "angles.csv", [r for block in records for r in block])
