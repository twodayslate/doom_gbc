"""Compare display deadlines on the same 12 routes with pending-page checks."""

from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from hashlib import sha256

import build111
from bench111 import BEFORE, OUT
from build101 import WINDOW
from columns102 import save
from frame98 import CASES
from verifyqueue98 import check


def evaluate(spec):
    variant, grid, row, lookup, hit, deadline, extra, poll, view = spec
    args = dict(
        grid=grid,
        row=row,
        lookup=lookup,
        hit=hit,
        deadline=deadline,
        extra=extra,
        poll=poll,
        view=view,
    )
    rom = build111.parts(BEFORE.read_bytes(), variant, **args)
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
        )
        for route in CASES
    ]
    fps = [r["fps"] for r in rows]
    item = dict(
        variant=variant,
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


def sweep():
    specs = [
        (k, 118, 124, 84, 100, 104, 76, 111, 104)
        for k in ("setup", "rows", "grid", "combined")
    ]
    specs += [
        ("both", grid, row, lookup, 100, 104, 76, 111, 104)
        for grid, row in ((112, 122), (118, 126), (122, 126), (126, 130))
        for lookup in (84, 90, 96, 98, 102, 106)
    ]
    specs += [
        ("both", 122, 126, 98, 100, deadline, extra, poll, 104)
        for deadline, extra in (
            (96, 68),
            (98, 76),
            (100, 72),
            (102, 76),
            (104, 76),
            (106, 78),
        )
        for poll in (106, 109, 112, 114)
    ]
    return specs


def refine():
    return [
        ("both", grid, 126, lookup, 100, deadline, 76, poll, 104)
        for grid, lookup in ((122, 96), (122, 98), (124, 99), (120, 96))
        for deadline in (100, 101, 102, 103)
        for poll in (111, 113, 114)
    ]


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "trials.csv", list(pool.map(evaluate, sweep())))
        save(OUT / "refine.csv", list(pool.map(evaluate, refine())))
