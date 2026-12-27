"""Separate refresh-driven input changes from per-command simulation changes."""

import csv
from hashlib import sha256
from bench98 import BEFORE, OUT, PIN
from compare_single import ROUTES
from measure90 import VIEW_SHARED, camera, measure


def stream(rom, route, delta, feed=None):
    (x, y, yaw), buttons, n = ROUTES[route]
    c = camera(rom)
    gb = c.gb
    m = gb.memory
    trace = []
    spawn = None

    # $7595 precedes pop_command, $75BF follows game_tick.
    def enter(_):
        nonlocal spawn
        if m[0xC1A4] != 1:
            return
        i = m[0xCD12] + m[0xCD13] * 256
        if feed is not None and i < len(feed):
            if i == 0:
                spawn = (m[0xC182] + 256 * m[0xC183], m[0xC184] + 256 * m[0xC185])
            m[5, 0xDE00 + (i & 511)] = feed[i]

    def leave(_):
        if m[0xC1A4] != 1:
            return
        i = (m[0xCD12] + m[0xCD13] * 256) - 1
        # Sequence, command, clock, HP, ammo, yaw, XY, things and both shot arrays.
        trace.append(
            (
                i,
                m[0xCD16],
                m[0xC18A],
                m[0xC19B],
                m[0xC19D],
                m[0xC197],
                bytes(m[0xC182:0xC186]),
                bytes(m[4, 0xD000 : 0xD000 + 6 * len(c.m.actors)]),
                bytes(m[4, 0xDDE0:0xDE10]) + bytes(m[4, 0xDD00:0xDD50]),
            )
        )

    try:
        gb.hook_register(238, 0x7595, enter, None)
        gb.hook_register(238, 0x75BF, leave, None)
        # The forced run is indexed by simulation command. Replaying a
        # direction before the weapon has risen can change XY during setup.
        # Still check every resulting position in check(), including tic 0.
        setup = {} if feed is None else {"replay_spawn": lambda: spawn}
        c.view(x, y, (yaw + delta) & 255, VIEW_SHARED, **setup)
        ready = len(trace)
        result = measure(gb, buttons, n)
        if feed is not None:
            # Command counts can differ by a few ticks at a fixed number
            # of refreshes. Finish every original command before comparing.
            for _ in range(60):
                if len(trace) >= len(feed):
                    break
                gb.tick(1, True)
            assert len(trace) >= len(feed) and not m[0xCD18]
        return result, trace, ready
    finally:
        gb.stop(save=False)


def first_key(trace):
    return next((t[0] for t in trace if t[1]), None)


def check(rom, candidate, route, delta):
    previous, old, old_start = stream(rom, route, delta)
    current, new, new_start = stream(candidate, route, delta)
    # Feed the original sequence through the real pop_command path. Only
    # this third diagnostic run changes inputs. Never report its speed.
    sync, forced, _ = stream(candidate, route, delta, [t[1] for t in old])
    for data, trace in ((previous, old), (current, new), (sync, forced)):
        assert not data["overflow"] and data["end_mode"] == 1
        assert [t[0] for t in trace] == list(range(len(trace)))
    common = min(len(old), len(new))
    same = next((i for i in range(common) if old[i][1] != new[i][1]), common)
    assert old[:same] == new[:same], (route, delta, "before input divergence")
    n = len(old)
    assert n > 60 and len(forced) >= n
    for i in range(n):
        assert forced[i] == old[i], (
            route,
            delta,
            i,
            [j for j, (a, b) in enumerate(zip(forced[i], old[i])) if a != b],
        )
    return dict(
        route=route,
        delta=delta,
        before_ready_tics=old_start,
        after_ready_tics=new_start,
        before_first_input=first_key(old),
        after_first_input=first_key(new),
        before_inputs=len(old),
        after_inputs=len(new),
        before_hp=previous["hp_end"],
        after_hp=current["hp_end"],
        natural_common_prefix=same,
        replay_tics=n,
        matched_tics=n,
        matched_hp=forced[n - 1][3],
        sha256=sha256(candidate).hexdigest(),
    )


def run():
    rom = BEFORE.read_bytes()
    candidate = (OUT / "both.gbc").read_bytes()
    assert sha256(rom).hexdigest() == PIN
    rows = []
    for route in (
        "combat-offset",
        "walkway-offset",
        "climb-offset",
        "turn",
        "fire",
        "combat",
        "walk",
        "climb",
        "walkway",
        "offset",
        "curved",
        "reverse",
    ):
        for delta in (-4, -2, -1, 0, 1, 2, 4) if route.endswith("-offset") else (0,):
            row = check(rom, candidate, route, delta)
            print(row, flush=True)
            rows.append(row)
    with (OUT / "input-checks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    run()
