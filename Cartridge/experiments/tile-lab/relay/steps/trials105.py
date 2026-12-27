"""Rebuild the walking and map trials and reproduce display scheduling sweeps.

All rows except the separate live-shot experiment time the same six routes.
The final sweep also checks primary routes and every deferred page.
"""

from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from statistics import mean

from bench105 import BEFORE, OUT
from build101 import WINDOW
from build105 import parts, schedule, link
from columns102 import save
from compile_relay import PAGE, checksum
from frame98 import CASES, collect
from verifyqueue98 import check


# Letters identify independent switches in parts(). P is the visibility
# list, D the experimental direct block copy into the resident window.
def options(key):
    return {
        k: letter in key
        for k, letter in zip(("foot", "tree", "actor", "portals", "direct"), "FTAPD")
    }


@lru_cache(maxsize=4)
def image(key):
    return parts(BEFORE.read_bytes(), **options(key))


def measure(spec):
    key, d, e, verify = spec
    data = schedule(image(key), d, e)
    if verify:
        rows = [check(data, r, True, d, e, weapon_window=WINDOW) for r in CASES]
        rates = {m["route"]: m["fps"] for m in rows[6:]}
        extra = dict(
            primary=round(mean(m["fps"] for m in rows[:6]), 4),
            ammo_ms=rows[9]["first_ammo_ms"],
            hold_ms=max(m["hold_ms"] for m in rows),
            missed=sum(m["missed_blanks"] for m in rows),
            max_missed=max(m["max_missed"] for m in rows),
        )
    else:
        stats = {r: collect(data, r, False)[1] for r in CASES[6:]}
        assert all(not m["overflow"] and m["end_mode"] == 1 for m in stats.values())
        rates = {r: m["world_fps"] for r, m in stats.items()}
        extra = dict(
            ammo_ms=stats["combat-offset"]["first_ammo_drop_ms"],
            hold_ms=max(m["longest_hold_ms"] for m in stats.values()),
        )
    return dict(
        changes=key,
        deadline=d,
        extra=e,
        fps=round(mean(rates.values()), 4),
        **rates,
        **extra,
        sha256=sha256(data).hexdigest(),
    )


def shot_gate(limit):
    # Rejected experiment. After the initial deadline test, compare LY
    # against a tighter cutoff when LIVE_SHOTS has active projectile bits.
    # Keep AF intact on the ordinary path and the existing weapon window.
    data = bytearray(link(BEFORE.read_bytes()))
    base = 237 * PAGE
    assert data[base + 0x7774 : base + 0x7779] == bytes.fromhex("38 10 18 23 00")
    data[base + 0x7774 : base + 0x7779] = bytes.fromhex("da e0 7f 18 22")
    code = bytes.fromhex(
        f"f5 fa f7 cc e6 3f 28 09 f1 fe {limit:02x} d2 9b 77 c3 86 77 f1 c3 86 77"
    )
    start = base + 0x7FE0
    assert data[start : start + len(code)] == bytes([255]) * len(code)
    data[start : start + len(code)] = code
    rom = checksum(data)
    row = dict(limit=limit)
    for route in ("walkway", "walkway-offset"):
        result = collect(rom, route, False)[1]
        assert not result["overflow"] and result["end_mode"] == 1
        row[route] = result["world_fps"]
        row[route + "_ms"] = result["longest_hold_ms"]
    return dict(**row, sha256=sha256(rom).hexdigest())


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions for trial checks")
    specs = {
        (key, 78, 60, False)
        for key in (
            "",
            "F",
            "T",
            "FT",
            "PD",
            "FPD",
            "TPD",
            "FTD",
            "A",
            "FA",
            "FTA",
            "FAPD",
            "FAP",
            "P",
            "TP",
        )
    }
    specs.update(
        (key, d, e, False)
        for key in ("FTP", "FTPD")
        for d in range(72, 89, 2)
        for e in (56, 60)
    )
    specs.update(
        (key, d, e, False)
        for key in ("FTP", "FTPD", "FTAP", "FTAPD", "FP")
        for d, e in [
            (78, 60),
            (78, 46),
            (78, 36),
            (94, 58),
            (94, 46),
            (100, 42),
            (100, 52),
            (102, 60),
            (86, 36),
            (84, 64),
            (88, 50),
        ]
    )
    deadlines = [
        (78, 60),
        (94, 58),
        (96, 60),
        (98, 58),
        (100, 52),
        (102, 60),
        (104, 60),
        (108, 52),
        (110, 60),
        (114, 54),
        (118, 58),
        (122, 52),
        (126, 56),
        (100, 60),
        (98, 52),
        (104, 52),
    ]
    verified = [(k, d, e, True) for d, e in deadlines for k in ("FTAP", "FTAPD")]
    with ProcessPoolExecutor(max_workers=5) as pool:
        save(OUT / "movement-trials.csv", list(pool.map(measure, sorted(specs))))
        queue = list(pool.map(measure, verified))
        assert (
            sum(
                r["sha256"] == sha256((OUT / "both.gbc").read_bytes()).hexdigest()
                for r in queue
            )
            == 1
        )
        save(OUT / "budgets.csv", queue)
        save(OUT / "shot-gate.csv", list(pool.map(shot_gate, range(56, 93, 4))))


if __name__ == "__main__":
    run()
