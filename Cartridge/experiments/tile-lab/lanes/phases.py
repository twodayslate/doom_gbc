"""Split the SM83 column loop into ray casting, bookkeeping and surface work."""

import numpy as np

from command_history import symbols_for
from measure90 import camera, measure, shots, VIEW_SHARED
from measure_lanes import path
from shade import save
from trial import route


def parts(gb, filename):
    bank = symbols_for(filename)["_render_source_bsp"] >> 16
    code = filename.read_bytes()[bank * 16384 : (bank + 1) * 16384]
    # All hooks are in ROM. The caster itself runs from a patched WRAM copy.
    marks = [
        ("column", "21a9ff2a666fe5f0a8", 0),
        ("cast", "cd00d6fa54d5b7", 0),
        ("return", "cd00d6fa54d5b7", 3),
        ("paint", "3e03ea0040afe0a0e0a53e1c", 0),
        ("end", "21a8ff347efe14da", 0),
    ]
    start = {}
    rows = []

    def stamp(label):
        now = gb._cycles()
        if label == "column":
            start.clear()
        if label in start:
            return  # breakpoint retry at a refresh boundary
        start[label] = now
        if label == "end" and "column" in start:
            assert ("cast" in start) == ("return" in start)
            cost = start.get("return", 0) - start.get("cast", 0)
            setup = start["paint"] - start["column"] - cost
            paint = now - start["paint"]
            assert setup > 0 and paint > 0 and cost >= 0
            rows.append([setup, cost, paint])

    for name, pattern, offset in marks:
        key = bytes.fromhex(pattern)
        assert code.count(key) == 1
        gb.hook_register(bank, 0x4000 + code.index(key) + offset, stamp, name)
    return rows


def split(tag, name, idx, keys):
    rom = path(tag)
    data = rom.read_bytes()
    c = camera(data)
    try:
        x, y, yaw = 1856, 1616, 192
        if idx is not None:
            s = [s for s in shots()[0] if s.background][idx]
            x, y, yaw = s.camera[:3]
            x, y = x - c.m.ox, c.m.oy - y
        gb = c.view(x, y, yaw, VIEW_SHARED)
        rows = parts(gb, rom)
        control, _ = route(data, name, keys, False)
        actual = measure(gb, keys, control["frames"])
        assert actual == control, (actual, control)
        arr = np.array(rows)
        assert len(arr) > 0
        setup, cast, paint = arr.mean(axis=0)
        return dict(
            build=tag,
            route=name,
            columns=len(rows),
            traced=np.count_nonzero(arr[:, 1]),
            setup_clocks=round(setup, 1),
            cast_clocks=round(cast, 1),
            surface_clocks=round(paint, 1),
            total_clocks=round(setup + cast + paint, 1),
            surface_pct=round(100 * paint / (setup + cast + paint), 2),
        )
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    rows = []
    for name, idx, keys in [
        ("early", None, ["up"]),
        ("walk", None, ["up"]),
        ("climb", 1, ["up"]),
        ("stairs", 1, ["up"]),
        ("turn", None, ["right"]),
        ("zigzag", 3, ["right"]),
        ("fight", 6, ["right", "a"]),
    ]:
        for tag in ("fixed", "lanes"):
            row = split(tag, name, idx, keys)
            print(row, flush=True)
            rows.append(row)
    save("phases", rows)
