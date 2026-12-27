"""Re-run the four observed late switches and compare their actual LCD lines."""

from hashlib import sha256
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, measure, collect
from columns102 import save
from tune113 import BOUNDARY_CASES
from trials113 import OUT, source, build113


def run(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    events = []
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m, reg = gb.memory, gb.register_file

        def step(name):
            events.append(
                (name, gb.frame_count, m[0xFF44], m[0xFF41] & 3, reg.B, reg.C)
            )

        for pc, name in (
            (0x76E1, "admit"),
            (0x7709, "upload"),
            (0x776B, "switch"),
            (0x77E6, "switch2"),
        ):
            gb.hook_register(244, pc, step, name)
        timed = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert timed == collect(rom, route, False)[1] and not timed["overflow"]
    flips = [e for e in events if e[0].startswith("switch")]
    late = [e for e in flips if not 144 <= e[2] <= 153]
    boundary = [e for e in events if e[0] == "admit" and e[4] == 147 and not e[5]]
    stale = [e for e in boundary if e[2] != 147]
    return dict(
        route=route,
        flips=len(flips),
        min_ly=min(e[2] for e in flips),
        max_ly=max(e[2] for e in flips),
        late=len(late),
        first_late=late[0][1] if late else "",
        mode=late[0][3] if late else "",
        last_chance=len(boundary),
        stale=len(stale),
        sha256=sha256(rom).hexdigest(),
    )


def main():
    out = []
    for p, g, lut in BOUNDARY_CASES:
        for guarded in (False, True):
            rom = build113.pace(
                source("bsx" if guarded else "bs"), 102, 76, p, 104, g, lut
            )
            r = run(rom, "walkway-offset")
            print(r, flush=True)
            assert (r["late"] == 0) == guarded
            out.append(
                dict(
                    test="guarded" if guarded else "rejected",
                    poll=p,
                    grid=g,
                    lookup=lut,
                    **r,
                )
            )
    rom = (OUT / "both.gbc").read_bytes()
    for route in CASES:
        r = run(rom, route)
        assert not r["late"]
        out.append(
            dict(
                test="selected",
                poll=build113.POLL,
                grid=build113.GRID,
                lookup=build113.LOOKUP,
                **r,
            )
        )
    save(OUT / "boundary.csv", out)


if __name__ == "__main__":
    main()
