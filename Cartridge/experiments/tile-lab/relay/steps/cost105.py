"""Profile native walking on the same simulation commands as the parity test."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from columns102 import save
from rgb102 import assemble
import verifywalk105 as walk
from bench105 import BEFORE, OUT


def profile(rom, changed):
    # Each pair brackets a CALL and its continuation in the caller, so
    # time includes any bank transition, interrupt and callee work.
    hooks = {
        "walk": (238, 0x705D, 0x7060),
        "step": (238, 0x4966, 0x4969),
        "gather": (251, 0x4D7E, 0x4D81),
        "contact": (251, 0x4D9C, 0x4D9F),
        "player": (251, 0x4DC7, 0x4DCA),
        "bsp": (250, 0x4D0F, 0x4D12),
        "fill": (238, 0x4B76, 0x4B79),
        "zone": (238, 0x4B8C, 0x4B8F),
    }
    load = (
        assemble(Path(__file__).with_name("foot105.asm"))[1]["LoadBlock"]
        if changed
        else 0x4968
    )
    hooks["load"] = (250, load, load + 3)
    c = walk.camera(rom)
    g, m = c.gb, c.gb.memory
    view = c.view
    routes = iter(walk.cases)
    elapsed = Counter()
    calls = Counter()
    active = {}

    def start(x, y, yaw, mode):
        nonlocal route
        assert not active
        route = next(routes)
        assert (x, y, yaw) == route[1:4]
        return view(x, y, yaw, mode)

    route = None

    def stamp(event):
        tag, begin = event
        now = g._cycles()
        if begin:
            if tag == "walk":
                i = m[0xCD12] + 256 * m[0xCD13]
                if not 1 <= i <= len(route[-1]):
                    return
            elif "walk" not in active:
                return
            # RETI can revisit a hooked instruction before it executes.
            active.setdefault(tag, now)
        elif tag in active:
            key = route[0], tag
            elapsed[key] += now - active.pop(tag)
            calls[key] += 1
            if tag == "walk":
                assert not active

    for tag, (bank, a, b) in hooks.items():
        g.hook_register(bank, a, stamp, (tag, True))
        g.hook_register(bank, b, stamp, (tag, False))
    with patch.object(walk, "camera", lambda data: c), patch.object(c, "view", start):
        replay = walk.play(rom)
    result = []
    for key, n in calls.items():
        name, tag = key
        assert calls[name, "walk"] == len(replay[name]), (
            name,
            calls[name, "walk"],
            len(replay[name]),
        )
        result.append(
            dict(
                route=name,
                stage=tag,
                calls=n,
                cycles=elapsed[key],
                mean_call=round(elapsed[key] / n, 1),
                mean_tic=round(elapsed[key] / len(replay[name]), 1),
            )
        )
    assert len({r["route"] for r in result}) == len(walk.cases)
    return result, replay


def run(before, after):
    rows = []
    old = None
    for label, path in (("before", before), ("after", after)):
        data = path.read_bytes()
        result, replay = profile(data, label == "after")
        if old:
            assert old == replay
        old = replay
        rows.extend(
            dict(build=label, **r, sha256=sha256(data).hexdigest()) for r in result
        )
    save(after.parent / "walking.csv", rows)
    print(len(rows), "movement stage totals")


if __name__ == "__main__":
    run(BEFORE, OUT / "both.gbc")
