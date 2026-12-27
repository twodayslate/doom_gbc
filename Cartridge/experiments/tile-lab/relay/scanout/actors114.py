"""Check monster call arguments before and after real display interruptions."""

from collections import Counter
from hashlib import sha256

from build114 import OUT
from columns102 import save
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, collect, measure

# Site, register pair (E,HL) required by bankcall, bytes on the stack.
SITES = {
    "look": (0x5504, 238, 0x4B97, 8),
    "sight": (0x5649, 238, 0x4B97, 8),
    "chase": (0x572E, 250, 0x5637, 4),
}


def inspect(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    events = []
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m, r = gb.memory, gb.register_file

        def mark(tag):
            key, entry = tag
            size = SITES[key][-1]
            events.append(
                (
                    key,
                    entry,
                    r.SP,
                    m[0xFF70] & 7,
                    bytes(m[r.SP : r.SP + size]),
                    m[0xC28A],
                    r.E,
                    r.HL,
                )
            )

        for key, (pc, *_) in SITES.items():
            gb.hook_register(247, pc, mark, (key, True))
            gb.hook_register(247, pc + 3, mark, (key, False))
        result = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1] and not result["overflow"]
    tally = Counter()
    start = end = None
    for event in events:
        key, enter, sp, bank, args, pending, e, hl = event
        if enter:
            # A timer interrupt can bring the instruction cursor back
            # to a watched PC before the instruction itself has executed.
            assert start is None or event == start
            start = event
            continue
        if start is None:
            assert event == end
            continue
        assert (key, sp, bank, args) == (start[0], *start[2:5])
        assert (e, hl) == SITES[key][1:3]
        assert pending in (0, start[5])
        tally[key, "visits"] += 1
        tally[key, "pending"] += bool(start[5])
        tally[key, "sent"] += bool(start[5] and not pending)
        end = event
        start = None
    return [
        dict(
            route=route,
            operation=key,
            **{k: tally[key, k] for k in ("visits", "pending", "sent")},
            sha256=sha256(rom).hexdigest(),
        )
        for key in SITES
    ]


if __name__ == "__main__":
    data = (OUT / "both.gbc").read_bytes()
    rows = [r for route in CASES for r in inspect(data, route)]
    assert sum(r["sent"] for r in rows) > 0
    save(OUT / "actor-calls.csv", rows)
