"""Screen geometry variants on the six grid paths and check queue deadlines."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from statistics import mean
from columns102 import save
from bench110 import BEFORE, OUT
from build110 import parts, pace
from frame98 import CASES
from verifyqueue98 import check
import build109
import build110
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


def pilot():
    from itertools import product

    options = [
        "".join(f for f, x in zip(("r", "dtu", "w", "b", "h"), bits) if x)
        for bits in product(range(2), repeat=5)
    ]
    with ProcessPoolExecutor(5) as pool:
        save(
            OUT / "pilot.csv",
            list(pool.map(clocks, [(f, 98, 64, 112, 104) for f in options])),
        )


def screen():
    specs = [
        ("rdtuwbh", d, e, 112, 104)
        for d in (86, 90, 94, 96, 98, 100, 102, 104, 106, 108, 110, 112)
        for e in (54, 58, 60, 62, 64, 66, 68, 70, 72, 74, 78)
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "screen.csv", list(pool.map(short, specs)))


def finalists():
    specs = [
        ("rdtuwbh", d, e, 112, 104)
        for d in (96, 98, 100, 102, 104, 106)
        for e in (76, 77, 78, 79, 80)
    ]
    with ProcessPoolExecutor(5) as pool:
        save(OUT / "finalists.csv", list(pool.map(clocks, specs)))


def ramps():
    from frame98 import profile

    rows = []
    for flags in ("", "p", "rdtuwbh", "rdtuwbhp"):
        rom = image(flags)
        for r in CASES[6:]:
            row = dict(flags=flags, **profile(rom, r), sha256=sha256(rom).hexdigest())
            rows.append(row)
            print(flags, r, row["fps"], row["grid"], flush=True)
    save(OUT / "ramps.csv", rows)


def windows():
    specs = [
        (f, d, e, p, v)
        for f in ("rdtuwbh", "rdtuwbhp")
        for d, e in ((98, 64), (100, 78), (104, 76), (98, 78), (104, 68))
        for p, v in (
            (112, 104),
            (111, 104),
            (110, 104),
            (114, 104),
            (116, 104),
            (108, 104),
            (112, 102),
            (112, 106),
            (114, 108),
            (110, 110),
            (116, 110),
        )
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "windows.csv", list(pool.map(short, specs)))


def fine():
    specs = [
        ("rdtuwbh", d, e, p, 104)
        for d, e in (
            (104, 76),
            (104, 77),
            (104, 78),
            (102, 78),
            (104, 64),
            (103, 76),
            (105, 76),
        )
        for p in (109, 110, 111, 112)
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "fine.csv", list(pool.map(clocks, specs)))


def factorial():
    specs = [
        (flags, s.DEADLINE, s.EXTRA, s.POLL, s.VIEW)
        for flags in ("", "r", "dtu", "wbh", "rdtu", "rwbh", "dtuwbh", build110.SELECT)
        for s in (build109, build110)
    ]
    with ProcessPoolExecutor(5) as pool:
        save(OUT / "factorial.csv", list(pool.map(clocks, specs)))


if __name__ == "__main__":
    pilot()
    screen()
    finalists()
    ramps()
    windows()
    fine()
    factorial()
