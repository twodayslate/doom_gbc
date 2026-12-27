"""Profile the moving camera at each sector transition, excluding LCD uploads."""

from collections import Counter
from hashlib import sha256

from frame98 import CASES, HOOKS, VIEW_SHARED, ROUTES, collect, camera, measure
from stages94 import PROBES
from columns102 import save
from bench112 import BEFORE, OUT, PIN


def sample(rom, route):
    c = camera(rom)
    events = []
    try:
        pose, keys, n = ROUTES[route]
        gb = c.view(*pose, VIEW_SHARED)

        def add(tag):
            events.append((tag, gb._cycles()))

        probes = {k: v for k, v in PROBES.items() if k != "floor"}
        probes.update(
            hidden=(115, 0x4C82),
            drop=(115, 0x4000),
            rise=(115, 0x421B),
            water=(115, 0x46AE),
            dry=(115, 0x421E),
            published=(115, 0x4054),
            crest=(115, 0x4687),
        )
        for name in ("present", "-present"):
            probes[name] = HOOKS[name]
        for tag, pc in probes.items():
            gb.hook_register(*pc, add, tag)
        result = measure(gb, keys, n)
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1] and not result["overflow"]
    counts = Counter()
    total = Counter()
    current = None
    for tag, cycle in events:
        if tag == "begin":
            current = Counter()
            start = cycle
            prior = cycle
            key = "begin"
            continue
        if current is None:
            continue
        if tag == "present":
            pending = cycle
            continue
        if tag == "-present":
            elapsed = cycle - pending
            prior += elapsed
            current["display"] += elapsed
            continue
        current[key] += cycle - prior
        prior = cycle
        if tag == "end":
            assert sum(current.values()) == cycle - start
            total.update(current)
            counts["draws"] += 1
            current = None
            continue
        key = tag
    draws = counts["draws"]
    assert draws > 20
    groups = dict(
        setup=["begin", "column", "save", "bounds", "finish", "exit"],
        rays=["kernel"],
        crossings=["record", "hidden", "floor_test"],
        ceiling=["ceiling"],
        drop=["drop", "published"],
        rise=["rise", "crest"],
        water=["water"],
        dry=["dry"],
        wall=["wall"],
    )
    vals = {k: sum(total[p] for p in parts) for k, parts in groups.items()}
    assert sum(vals.values()) == sum(total.values()) - total["display"]
    vals["floor"] = sum(vals[k] for k in ("drop", "rise", "water", "dry"))
    vals["raster"] = sum(total.values()) - total["display"]
    return dict(
        route=route,
        draws=draws,
        fps=result["world_fps"],
        **{k: round(v / draws, 1) for k, v in vals.items()},
    )


def main():
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    rows = []
    for tag, rom in [
        ("before", BEFORE.read_bytes()),
        ("after", (OUT / "both.gbc").read_bytes()),
    ]:
        for route in CASES[6:]:
            r = dict(build=tag, **sample(rom, route), sha256=sha256(rom).hexdigest())
            print(r, flush=True)
            rows.append(r)
    save(OUT / "moving.csv", rows)


if __name__ == "__main__":
    main()
