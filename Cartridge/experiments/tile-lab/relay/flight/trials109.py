"""Screen projectile variants on the six grid paths and check queue deadlines."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from statistics import mean
from columns102 import save
from bench109 import BEFORE, OUT
from build109 import parts, pace
from frame98 import CASES
from verifyqueue98 import check
import build108
import build109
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


def short(spec):
    flags, d, e, h, v = spec
    data = pace(image(flags), d, e, poll=h, view=v)
    rows = [run_route(data, r, d, e, h, v) for r in CASES[9:]]
    fps = [r["fps"] for r in rows]
    row = dict(
        flags=flags,
        deadline=d,
        extra=e,
        poll=h,
        view=v,
        combat=fps[0],
        walkway=fps[1],
        stairs=fps[2],
        mean=round(mean(fps), 4),
        missed=sum(r["missed_blanks"] for r in rows),
        walk_missed=rows[1]["missed_blanks"],
        worst=max(r["max_missed"] for r in rows),
        hold=max(r["hold_ms"] for r in rows),
        ammo=rows[0]["first_ammo_ms"],
        sha256=sha256(data).hexdigest(),
    )
    print(*(list(row.values())[:-1]), flush=True)
    return row


def screen():
    specs = [
        ("mnclbkst", d, e, h, v)
        for d in (84, 88, 90, 92, 94, 96, 98, 100, 104, 106, 108)
        for e in (56, 60, 64, 68, 72, 74, 78)
        for h, v in ((112, 104), (116, 104))
    ]
    with ProcessPoolExecutor(7) as pool:
        save(OUT / "screen.csv", list(pool.map(short, specs)))


def individual():
    flags = (
        "",
        "m",
        "n",
        "c",
        "nc",
        "l",
        "b",
        "k",
        "lbk",
        "mnclbk",
        "s",
        "t",
        "st",
        "mnclbkst",
    )
    with ProcessPoolExecutor(6) as pool:
        save(
            OUT / "individual.csv",
            list(pool.map(clocks, [(f, 98, 74, 112, 104) for f in flags])),
        )


def windows():
    specs = [
        (k, d, e, h, v)
        for k in ("mnclbkst", "mnclbkstx")
        for d, e in ((90, 64), (98, 64), (98, 74), (104, 70), (108, 78))
        for h, v in (
            (108, 104),
            (111, 104),
            (112, 102),
            (112, 104),
            (112, 106),
            (112, 108),
            (112, 112),
            (112, 116),
            (116, 108),
            (118, 104),
            (122, 104),
            (126, 104),
            (120, 116),
        )
    ]
    with ProcessPoolExecutor(7) as pool:
        save(OUT / "windows.csv", list(pool.map(short, specs)))


def finalists():
    specs = [
        ("mnclbkst", d, e, 112, 104)
        for d, e in ((90, 64), (98, 64), (100, 64), (108, 78), (96, 64))
    ]
    with ProcessPoolExecutor(2) as pool:
        save(OUT / "finalists.csv", list(pool.map(clocks, specs)))


def fine():
    specs = [
        ("mnclbkst", d, e, 112, 104)
        for d in (98, 102, 105)
        for e in (63, 65, 66, 67, 75, 76, 77, 79, 80, 82, 84)
    ]
    with ProcessPoolExecutor(5) as pool:
        save(OUT / "fine.csv", list(pool.map(clocks, specs)))


def factorial():
    selected = build109.SELECT
    specs = [
        (flags, b.DEADLINE, b.EXTRA, b.POLL, b.VIEW)
        for flags in ("", "mnclbk", "st", selected)
        for b in (build108, build109)
    ]
    with ProcessPoolExecutor(4) as pool:
        save(OUT / "factorial.csv", list(pool.map(clocks, specs)))


if __name__ == "__main__":
    individual()
    screen()
    windows()
    finalists()
    fine()
    factorial()
