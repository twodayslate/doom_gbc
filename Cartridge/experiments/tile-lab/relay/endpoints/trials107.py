"""Screen geometry variants on the six grid paths and check queue deadlines."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from itertools import product
from statistics import mean
from columns102 import save
from bench107 import BEFORE, OUT
from build107 import parts, pace
from frame98 import CASES, collect, partition
from verifyqueue98 import check
from build106 import VIEW, POLL
from build101 import WINDOW


@lru_cache(maxsize=2)
def image(flags):
    return parts(BEFORE.read_bytes(), flags)


def trial(spec):
    flags, d, e = spec
    data = pace(image(flags), d, e, poll=POLL, view=VIEW)
    fps = {}
    waits = []
    holds = []
    grids = []
    visible = []
    for r in CASES[6:]:
        events, result = collect(data, r)
        assert not result["overflow"] and result["end_mode"] == 1
        rows = partition(events)
        fps[r] = result["world_fps"]
        visible.append(result["LCD_fps"])
        holds.append(result["longest_hold_ms"])
        if r == "combat-offset":
            ammo = result["first_ammo_drop_ms"]
        grids.append(mean(v["grid"] for v, _ in rows))
        waits.append(mean(v["wait"] for v, _ in rows))
    row = dict(
        flags=flags,
        deadline=d,
        extra=e,
        mean=round(mean(fps.values()), 5),
        visible=round(mean(visible), 5),
        cycles=round(mean(grids), 1),
        wait=round(mean(waits), 1),
        ammo=ammo,
        hold=max(holds),
        **fps,
        sha256=sha256(data).hexdigest(),
    )
    print(*list(row.values())[:-1], flush=True)
    return row


def sweep(specs, file):
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(trial, specs))
    save(OUT / file, rows)


def geometry():
    sweep(
        [
            ("".join(k for k, b in zip("rxcsw", bits) if b), 104, 56)
            for bits in product(range(2), repeat=5)
        ],
        "geometry.csv",
    )


def timing():
    sweep(
        [
            (k, d, e)
            for k in ("rxcsw", "rxcw", "xcs")
            for d, e in (
                (88, 56),
                (96, 56),
                (100, 56),
                (102, 56),
                (106, 56),
                (108, 56),
                (112, 56),
                (116, 56),
                (104, 48),
                (104, 52),
                (104, 60),
                (104, 64),
                (100, 60),
                (108, 60),
                (110, 64),
                (116, 64),
            )
        ],
        "budgets.csv",
    )


def clocks(spec):
    flags, d, e, *options = spec
    poll, view = options or (POLL, VIEW)
    data = pace(image(flags), d, e, poll=poll, view=view)
    rows = [
        check(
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
        for r in CASES
    ]
    fps = [r["fps"] for r in rows]
    row = dict(
        flags=flags,
        deadline=d,
        extra=e,
        **(dict(poll=poll, view=view) if options else {}),
        primary=round(mean(fps[:6]), 4),
        grid=round(mean(fps[6:]), 4),
        missed=sum(r["missed_blanks"] for r in rows),
        worst=max(r["max_missed"] for r in rows),
        hold=max(r["hold_ms"] for r in rows),
        ammo=rows[9]["first_ammo_ms"],
        **dict(zip(CASES, fps)),
        sha256=sha256(data).hexdigest(),
    )
    print(*list(row.values())[:-1], flush=True)
    return row


def budgets():
    specs = (
        [
            ("rxcsw", d, e)
            for d in (100, 104, 108, 112, 116)
            for e in (56, 60, 64, 68, 72)
        ]
        + [(k, 104, e) for k in ("", "xcs", "rxcw") for e in (56, 64)]
        + [("rxcsw", 104, e) for e in (61, 62, 63, 65, 66, 67)]
    )
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "pacing.csv", list(pool.map(clocks, specs)))


def window():
    specs = [
        ("rxcsw", d, e, h, v)
        for d, e in ((100, 64), (104, 64), (108, 72), (112, 72))
        for h, v in (
            (106, 108),
            (112, 108),
            (116, 108),
            (120, 108),
            (122, 108),
            (124, 108),
            (128, 108),
            (114, 104),
            (118, 112),
            (120, 116),
            (126, 112),
        )
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "windows.csv", list(pool.map(clocks, specs)))


def factorial():
    # Attribute differences to geometry and scheduling separately.
    import build107
    import build106

    presets = [
        (flags, t.DEADLINE, t.EXTRA, t.POLL, t.VIEW)
        for flags in ("", build107.SELECT)
        for t in (build106, build107)
    ]
    with ProcessPoolExecutor(4) as pool:
        save(OUT / "factorial.csv", list(pool.map(clocks, presets)))


if __name__ == "__main__":
    geometry()
    timing()
    budgets()
    window()
    factorial()
