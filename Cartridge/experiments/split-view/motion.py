"""Separate holds during motion from pauses in the input script."""

import csv
import struct
from inspect_views import rom
from project import OUT
from routes import measure, headroom


def track(name, test):
    g, keys = headroom.init(
        "textured-play" if name == "v89" else "fast", test, rom(name)
    )
    r = g.memory

    def pose():
        return (*struct.unpack("<HH", bytes(r[0xC182:0xC186])), r[0xC197])

    points = [pose()]
    page = r[0xFF40] & 8
    last = measure.bg(g)
    changed = [0]
    try:
        for t in measure.steps(g, keys):
            points.append(pose())
            if r[0xFF40] & 8 != page:
                page = r[0xFF40] & 8
                scene = measure.bg(g)
                if scene != last:
                    changed.append(t)
                last = scene
        assert t == len(keys)
    finally:
        g.stop(save=False)
    active = [bool(set(k.split("+")) & {"left", "right", "up", "down"}) for k in keys]
    speed = measure.HZ * sum(active[t - 1] for t in changed[1:]) / sum(active)

    def gap(first, last):
        return (last - first, first, last, len(set(points[first : last + 1])))

    holds = sorted(
        [gap(a, b) for a, b in zip(changed, changed[1:] + [len(keys)])], reverse=True
    )
    longest = holds[0]
    # Bound each wait by the contiguous interval of directional input.
    moving = (0, 0, 0, 0)
    start = 0
    for t, held in enumerate(active, 1):
        if held and (t in changed or t == len(keys) or not active[t]):
            moving = max(moving, gap(start, t))
            start = t
        elif not held:
            start = t

    def ms(h):
        return round(h[0] * 1000 / measure.HZ)

    return dict(
        name=name,
        test=test,
        active_ticks=sum(active),
        input_rate=round(speed, 2),
        max_ms=ms(longest),
        poses_in_max=longest[3],
        moving_gap_ms=ms(moving),
        moving_gap_start=moving[1],
        moving_gap_end=moving[2],
        poses=moving[3],
    )


if __name__ == "__main__":
    with (OUT / "motion.csv").open("w") as f:
        w = None
        for name in ("v89", "v84", "view80", "dense80"):
            for k in ("attack", "replay"):
                v = track(name, k)
                if w is None:
                    w = csv.DictWriter(f, fieldnames=list(v))
                    w.writeheader()
                w.writerow(v)
