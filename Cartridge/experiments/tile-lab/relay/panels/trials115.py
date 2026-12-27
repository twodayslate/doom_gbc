"""Compare map, collision and floor variants under the v114 workload."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from unittest.mock import patch
from hashlib import sha256
from columns102 import save
from frame98 import ROUTES
import trials114
import build114
import window105
from build115 import BEFORE, OUT, parts, pace
from compile_relay import checksum


@lru_cache(maxsize=1)
def previous():
    return BEFORE.read_bytes()


def evaluate(task):
    flag, spec = task
    b = previous()
    grid = spec[7] if len(spec) > 7 else 127
    spec = spec[:7]
    r = window105.patch(b, True, False) if flag == "v105" else parts(b, flag)
    data = bytearray(pace(r, spec))
    assert data[0xE9] == 127 and 0 < grid < 144
    data[0xE9] = grid
    rom = checksum(data)
    with patch.object(trials114, "parts", lambda *a: rom):
        result, failure = trials114.validate(spec)
    row = result or failure
    assert row["sha256"] == sha256(rom).hexdigest()
    return dict(change=flag or "before", grid_line=grid, **row)


def run(tasks, name):
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(evaluate, tasks))
    accepted = [r for r in rows if "continuous" in r]
    save(OUT / (name + ".csv"), accepted)
    failed = [r for r in rows if "continuous" not in r]
    if failed:
        save(OUT / (name + "-failed.csv"), failed)


def schedules():
    for d, e in ((112, 88), (108, 88), (114, 88), (112, 84), (112, 92), (118, 86)):
        for p in (106, 110, 114):
            for a, i in ((100, 115), (110, 120), (94, 110)):
                yield "rdms", ("wrgsc", d, e, p, 104, a, i)


def admission():
    for grid in (119, 123, 125, 127, 129, 131, 133):
        for v in (96, 100, 104, 108, 112):
            yield "rdms", ("wrgsc", 112, 92, 110, v, 110, 120, grid)
        for a, i in ((100, 115), (100, 120), (105, 120), (110, 115)):
            yield "rdms", ("wrgsc", 112, 92, 110, 104, a, i, grid)


def refine():
    for d, e in (
        (112, 92),
        (112, 94),
        (112, 96),
        (112, 98),
        (112, 100),
        (114, 96),
        (110, 96),
        (112, 102),
    ):
        for a, i in (
            (100, 115),
            (100, 120),
            (105, 120),
            (110, 120),
            (106, 116),
            (110, 117),
        ):
            yield "rdms", ("wrgsc", d, e, 110, 108, a, i)


def trials():
    for f in ("", "d", "v105", "r", "rd", "rm", "rdm", "s", "ds", "rms", "rdms"):
        yield f, build114.SELECT


def off_angle(task):
    """Recheck the longest pauses before choosing between schedules."""
    d, e, a, i = task
    timing = ("wrgsc", d, e, 110, 108, a, i)
    rom = pace(parts(BEFORE.read_bytes(), "rdms"), timing)
    digest = sha256(rom).hexdigest()
    rows = []
    for route in [
        "climb-offset",
        "climb",
        "combat-offset",
        "combat",
        "walkway-offset",
        "walkway",
    ]:
        (x, y, yaw), keys, n = ROUTES[route]
        for delta in (-9, 9) if route.startswith("climb") else (-6, 3, 6):
            with patch.dict(ROUTES, {route: ((x, y, (yaw + delta) & 255), keys, n)}):
                r = trials114.queue(rom, route, *timing)
            rows.append(
                dict(
                    deadline=d,
                    extra=e,
                    actor=a,
                    idle=i,
                    delta=delta,
                    **r,
                    sha256=digest,
                )
            )
    print(
        *task,
        sum(r["missed_blanks"] for r in rows),
        max(r["hold_ms"] for r in rows),
        sum(r["fps"] for r in rows),
        flush=True,
    )
    return rows


def secondary():
    with ProcessPoolExecutor(5) as pool:
        rows = list(
            pool.map(
                off_angle,
                [(112, e, 105, 120) for e in (94, 96, 98, 100)]
                + [
                    (110, 96, 105, 120),
                    (112, 100, 100, 120),
                    (112, 94, 100, 120),
                    (112, 96, 105, 115),
                    (112, 94, 100, 115),
                ],
            )
        )
    save(OUT / "secondary.csv", [r for batch in rows for r in batch])


if __name__ == "__main__":
    import sys

    name = sys.argv[1]
    if name == "direct":
        (OUT / "direct.gbc").write_bytes(window105.patch(previous(), True, False))
        sys.exit(0)
    if name == "secondary":
        secondary()
        sys.exit(0)
    run(
        list(
            dict(
                trials=trials, schedules=schedules, admission=admission, refine=refine
            )[name]()
        ),
        name,
    )
