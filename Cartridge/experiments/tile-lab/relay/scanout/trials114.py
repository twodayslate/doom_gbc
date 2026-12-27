"""Measure full-speed gameplay, queue integrity and cold-start controls."""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from statistics import mean
from unittest.mock import patch

import bench_relay
from build114 import BEFORE, OUT, parts, BASELINE
from columns102 import save
from frame98 import CASES
from play113 import Image
from verifyqueue98 import check


@lru_cache(maxsize=1)
def previous():
    return BEFORE.read_bytes()


def queue(rom, route, flags, deadline, extra, poll, view, actor=104, idle=132):
    return check(
        rom,
        route,
        True,
        deadline,
        extra,
        weapon_window=2,
        view_limit=view,
        defer_redraw=True,
        poll_line=poll,
        overlap=True,
        camera_pc=0x7622,
        rollover=(147 if "g" in flags else 148) if "w" in flags else 256,
        recovery="r" in flags,
        report_windows=True,
    )


def evaluate(spec):
    flags, deadline, extra, poll, view, *limit = spec
    rom = parts(previous(), *spec)
    rows = [queue(rom, route, *spec) for route in CASES]
    fps = [r["fps"] for r in rows]
    with patch.dict(bench_relay.ROMS, trial=Image(rom)):
        steps = [row for row, _ in bench_relay.controls("trial")]
    frames = sum(r["flips"] for r in steps)
    ticks = sum(r["refreshes"] for r in steps)
    assert ticks == 810 and not any(r["overflow"] for r in steps)
    item = dict(
        flags=flags,
        deadline=deadline,
        extra=extra,
        poll=poll,
        view=view,
        actor=(limit or [104])[0],
        idle=limit[1] if len(limit) > 1 else 132,
        frames=frames,
        continuous=round(frames * bench_relay.REFRESH_HZ / ticks, 3),
        primary=round(mean(fps[:6]), 4),
        grid=round(mean(fps[6:]), 4),
        **{
            k: sum(r[k] for r in rows)
            for k in ("queued", "recoveries", "rollovers", "missed_blanks")
        },
        worst=max(r["max_missed"] for r in rows),
        hold=max(r["hold_ms"] for r in rows),
        max_line=max(r["max_ly"] for r in rows),
        fire_ammo=rows[1]["first_ammo_ms"],
        fight_ammo=rows[2]["first_ammo_ms"],
        grid_ammo=rows[9]["first_ammo_ms"],
        **dict(zip(CASES, fps)),
        sha256=sha256(rom).hexdigest(),
    )
    print(*list(item.values())[:-1], flush=True)
    return item


def matrix():
    for flags in ("", "w", "r", "wr", "g", "wg", "rg", "wrg"):
        yield (flags, *BASELINE)
    for d in (94, 98, 102, 106, 110, 114, 118):
        for p in (110, 114, 118, 122, 126):
            if (d, p) != (102, 114):
                yield ("wrg", d, 76, p, 104)
    for v in (98, 104, 110, 116, 122):
        for e in (64, 72, 76, 80, 88, 96):
            if (e, v) != (76, 104):
                yield ("wrg", 102, e, 114, v)


def validate(spec):
    try:
        return evaluate(spec), None
    except AssertionError as err:
        detail = err.args[0] if err.args else None
        if not (
            isinstance(detail, tuple)
            and len(detail) == 4
            and detail[1] in ("flip", "flip2")
            and isinstance(detail[3], AssertionError)
            and detail[3].args == (0,)
        ):
            raise
        print("Rejected", spec, detail, flush=True)
        flags, d, e, p, v, *limit = spec
        return None, dict(
            flags=flags,
            deadline=d,
            extra=e,
            poll=p,
            view=v,
            actor=(limit or [104])[0],
            idle=limit[1] if len(limit) > 1 else 132,
            route=detail[0],
            frame=detail[2],
            ly=0,
            sha256=sha256(parts(previous(), *spec)).hexdigest(),
        )


def run(specs, name):
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(validate, specs))
    save(OUT / (name + ".csv"), [r for r, _ in rows if r])
    rejected = [r for _, r in rows if r]
    if rejected:
        save(OUT / (name + "-rejected.csv"), rejected)


def checkpoints():
    for f in ("s", "c", "sc"):
        for line in (90, 98, 104, 110, 116, 122):
            for d, p in ((102, 114), (110, 114), (114, 110)):
                yield ("wrg" + f, d, 76, p, 104, line)


def polls():
    for line in (112, 118, 123, 126, 129, 132):
        for d, p in ((110, 114), (114, 110)):
            for e in (76, 88, 96):
                for f, actor in (("wrg", 104), ("wrgsc", 110)):
                    yield (f, d, e, p, 104, actor, line)


def refine():
    for idle in (115, 116, 117, 118, 119, 120):
        for d, p in ((112, 110), (114, 110), (114, 114), (116, 110)):
            for actor in (100, 110, 118):
                yield ("wrgsc", d, 88, p, 104, actor, idle)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["refine"]:
        run(refine(), "refine")
    elif sys.argv[1:] == ["polls"]:
        run(polls(), "polls")
    elif sys.argv[1:] == ["checkpoints"]:
        run(checkpoints(), "checkpoints")
    else:
        run(matrix(), "trials")
