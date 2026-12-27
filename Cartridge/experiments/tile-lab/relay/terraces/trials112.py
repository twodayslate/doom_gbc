"""Compare display deadlines on the same 12 routes with pending-page checks."""

from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from functools import lru_cache
from hashlib import sha256

import build112
from bench112 import BEFORE, OUT
from build101 import WINDOW
from columns102 import save
from frame98 import CASES
from verifyqueue98 import check


@lru_cache(maxsize=3)
def source(flags):
    return build112.parts(BEFORE.read_bytes(), flags)


def evaluate(spec):
    flags, deadline, extra, poll, view, *timing = spec
    grid, lookup = timing or (122, 98)
    args = dict(
        deadline=deadline, extra=extra, poll=poll, view=view, grid=grid, lookup=lookup
    )
    rom = build112.pace(source(flags), deadline, extra, poll, view, grid, lookup)
    rows = [
        check(
            rom,
            route,
            True,
            deadline,
            extra,
            weapon_window=WINDOW,
            view_limit=view,
            defer_redraw=True,
            poll_line=poll,
            overlap=True,
            camera_pc=0x7622,
        )
        for route in CASES
    ]
    fps = [r["fps"] for r in rows]
    item = dict(
        flags=flags,
        **args,
        primary=round(mean(fps[:6]), 4),
        grid_mean=round(mean(fps[6:]), 4),
        missed=sum(r["missed_blanks"] for r in rows),
        grid_missed=sum(r["missed_blanks"] for r in rows[6:]),
        worst=max(r["max_missed"] for r in rows),
        hold=max(r["hold_ms"] for r in rows),
        fire_ammo=rows[1]["first_ammo_ms"],
        fight_ammo=rows[2]["first_ammo_ms"],
        grid_ammo=rows[9]["first_ammo_ms"],
        **dict(zip(CASES, fps)),
        sha256=sha256(rom).hexdigest(),
    )
    print(*list(item.values())[:-1], flush=True)
    return item


def variants():
    return [
        (f, 102, 76, 114, 104)
        for f in (
            "",
            "r",
            "d",
            "t",
            "w",
            "rd",
            "dt",
            "dw",
            "wt",
            "rdwt",
            "s",
            "sd",
            "sdt",
            "sdw",
            "sdwt",
        )
    ] + [(f, 102, 76, 114, 104, 127, 103) for f in ("", "d", "rdwt")]


def schedules():
    return [
        (f, d, 76, p, 104)
        for f in ("rdwt", "dw", "d", "sd")
        for d in (99, 101, 102, 104)
        for p in (110, 113, 116)
    ]


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "variants.csv", list(pool.map(evaluate, variants())))
        save(OUT / "schedules.csv", list(pool.map(evaluate, schedules())))
