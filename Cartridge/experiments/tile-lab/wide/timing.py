"""Clock actual world page publications on the audio-enabled CGB, then trace coverage."""

import sys
from measure90 import camera, VIEW_SHARED, measure
from precompute import OUT, BASE, WIDTHS, SPAWN, FIGHT, STAIRS, WALKWAY, save
import linker

ROUTES = {
    "turn": (SPAWN, ["right"], 300),
    "fire": (SPAWN, ["right", "a"], 300),
    "combat": (FIGHT, ["right", "a"], 300),
    "walk": (SPAWN, ["up"], 150),
    "climb": (STAIRS, ["up"], 150),
    "walkway": (WALKWAY, ["right"], 300),
    "offset": ((1856, 1584, 192), ["right"], 300),
    "curved": (SPAWN, ["up", "right"], 300),
    "reverse": (SPAWN, ["down", "left"], 300),
}


def path(name):
    return BASE if name == "before" else OUT / (name + ".gbc")


def trace(data, name, watch, stock=False):
    start, keys, n = ROUTES[name]
    c = camera(data)
    try:
        g = c.view(*start, VIEW_SHARED)
        events = []

        def count(label):
            events.append(label)

        if watch:
            for pos, key in (
                [(linker.BSP, "live")]
                if stock
                else [(linker.HIT, "wide"), (linker.MISS, "live")]
            ):
                g.hook_register(*pos, count, key)
        row = measure(g, keys, n)
        assert row["frames"] == n and not row["overflow"] and row["end_mode"] == 1, (
            name,
            row,
        )
        return row, events
    finally:
        c.gb.stop(save=False)


def run(tag):
    data = path(tag).read_bytes()
    for route in ROUTES:
        r, _ = trace(data, route, False)
        check, events = trace(data, route, True, tag == "before")
        assert check == r and events, (tag, route, check, r)
        changes = sum(x != y for x, y in zip(events, events[1:]))
        print(
            tag,
            route,
            r["world_fps"],
            events.count("wide"),
            len(events),
            changes,
            flush=True,
        )
        yield dict(
            build=tag,
            route=route,
            frames=r.pop("frames"),
            fps=r.pop("world_fps"),
            wide=events.count("wide"),
            live=events.count("live"),
            changes=changes,
            **r,
        )


if __name__ == "__main__":
    names = sys.argv[1:] or ["before"] + ["w" + str(i) for i in WIDTHS]
    out = []
    for name in names:
        out += list(run(name))
        save(
            ("play-timing" if names[0].startswith("play") else "timing")
            if len(names) > 1
            else "timing-" + name,
            out,
        )
