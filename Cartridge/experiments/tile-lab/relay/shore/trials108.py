"""Screen surface variants on the six grid paths and check queue deadlines."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from statistics import mean
from columns102 import save
from bench108 import BEFORE, OUT
from build108 import parts, pace
from frame98 import CASES
from verifyqueue98 import check
import build107
import build108
from build101 import WINDOW


@lru_cache(maxsize=2)
def image(flags):
    return parts(BEFORE.read_bytes(), flags)


def run_route(data, r, d, e, poll, view):
    return check(
        data,
        r,
        True,
        d,
        e,
        weapon_window=WINDOW,
        view_limit=view,
        defer_redraw=True,
        poll_line=poll,
    )


def clocks(spec):
    flags, d, e, poll, view = spec
    data = pace(image(flags), d, e, poll=poll, view=view)
    rows = [run_route(data, r, d, e, poll, view) for r in CASES]
    fps = [r["fps"] for r in rows]
    row = dict(
        flags=flags,
        deadline=d,
        extra=e,
        poll=poll,
        view=view,
        primary=round(mean(fps[:6]), 4),
        grid=round(mean(fps[6:]), 4),
        missed=sum(r["missed_blanks"] for r in rows),
        walk_missed=rows[10]["missed_blanks"],
        worst=max(r["max_missed"] for r in rows),
        hold=max(r["hold_ms"] for r in rows),
        ammo=rows[9]["first_ammo_ms"],
        **dict(zip(CASES, fps)),
        sha256=sha256(data).hexdigest(),
    )
    print(*list(row.values())[:-1], flush=True)
    return row


def budgets():
    specs = [
        ("sew", d, e, h, v)
        for d, e in (
            (100, 64),
            (96, 64),
            (104, 64),
            (108, 64),
            (100, 60),
            (100, 68),
            (104, 68),
            (104, 60),
        )
        for h, v in (
            (114, 104),
            (106, 104),
            (112, 104),
            (118, 104),
            (122, 104),
            (126, 104),
            (114, 108),
            (114, 100),
        )
    ]
    with ProcessPoolExecutor(7) as pool:
        save(OUT / "pacing.csv", list(pool.map(clocks, specs)))


def screen(spec):
    # Stop at the first lost combat or stair frame. For survivors, check
    # whether they match the best walkway rate from the broad sweep.
    d, e, h, v = spec
    data = pace(image("sew"), d, e, poll=h, view=v)
    row = dict(
        deadline=d, extra=e, poll=h, view=v, combat="", stairs="", walkway="", missed=0
    )
    for route, field, minimum in (
        ("combat-offset", "combat", 19.909),
        ("climb-offset", "stairs", 19.113),
        ("walkway-offset", "walkway", 17.918),
    ):
        result = run_route(data, route, d, e, h, v)
        row[field] = result["fps"]
        row["missed"] += result["missed_blanks"]
        if result["fps"] < minimum:
            break
    return row


def windows():
    specs = [
        ("sew", d, e, h, v)
        for d, e in ((100, 68), (104, 68), (106, 68), (108, 68), (102, 68), (104, 66))
        for h, v in (
            (110, 104),
            (112, 102),
            (114, 105),
            (115, 104),
            (116, 104),
            (117, 104),
            (114, 106),
        )
    ]
    with ProcessPoolExecutor(7) as pool:
        save(OUT / "windows.csv", list(pool.map(clocks, specs)))
        partial = [
            (d, e, h, 104)
            for d in (100, 104, 105, 102, 98)
            for h in (112, 116, 114)
            for e in (65, 67, 69, 70, 71, 72, 73, 74)
        ]
        save(OUT / "screen.csv", list(pool.map(screen, partial)))
        specs = [
            ("sew", d, e, h, 104)
            for d in (98, 99, 97, 96)
            for e, h in (
                (74, 112),
                (68, 116),
                (74, 114),
                (66, 116),
                (72, 116),
                (74, 116),
            )
        ]
        save(OUT / "shortlist.csv", list(pool.map(clocks, specs)))


def factorial():
    configs = [
        (flags, b.DEADLINE, b.EXTRA, b.POLL, b.VIEW)
        for flags in ("", "s", "e", "se", "w", "ew", "sw", "sew")
        for b in (build107, build108)
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "factorial.csv", list(pool.map(clocks, configs)))


if __name__ == "__main__":
    budgets()
    windows()
    factorial()
