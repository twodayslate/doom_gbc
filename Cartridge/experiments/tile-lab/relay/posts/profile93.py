"""Time matched secondary-grid redraws using the PyBoy 2.7.0 CPU counter.

Each pose forces two redraws. Both contribute equally. The first run records
only stage boundaries. The second adds per-column, floor change and rise hooks.
Check that additional hooks did not change any of the cycle deltas.

CPU T-cycle differences include interrupts and stalls within each interval.
The elapsed interval includes the deck and glue between named stages. A
change is a crossing of unequal floor heights, even if later clipped. The
multiple-rises group is a subset of the multiple-changes group. Draws enter
each group if at least one of their 20 columns qualifies. Use bench93.py to
measure page flips separately during play.
"""

from collections import Counter
from hashlib import sha256
from statistics import mean

import bench93
import expand
from measure90 import VIEW_SHARED, camera, shots

# Enter raster, return to caller, dispatch Pack and return to caller,
# call relief and return to caller, enter writer and reach its final RET.
STAGES = (
    (115, 0x4098),
    (20, 0x41A3),
    (234, 0x41B5),
    (234, 0x71F6),
    (236, 0x73EF),
    (236, 0x73F2),
    (118, 0x4000),
    (118, 0x4430),
)
FIELDS = ("raster", "pack", "relief", "writer", "elapsed")


def capture(rom, cases, detail):
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    events, columns, changes, rises = [], [], Counter(), Counter()
    masks = []
    data = {}
    posts = []

    def event(index):
        events.append((index, gb._cycles()))
        if index == 1 and detail:
            masks.append((columns.copy(), changes.copy(), rises.copy()))
            columns.clear()
            changes.clear()
            rises.clear()

    def column(_):
        columns.append((m[0xFFA8], gb._cycles()))

    def crossing(_):
        # Floor subtraction is far minus near. Carry flags a drop.
        x = m[0xFFA8]
        changes[x] += 1
        if not (gb.register_file.F & 0x10):
            rises[x] += 1

    try:
        for index, point in enumerate(STAGES):
            gb.hook_register(*point, event, index)
        if detail:
            # Each post runs to the next start or the loop exit ($4503).
            gb.hook_register(115, 0x40AC, column, None)
            gb.hook_register(115, 0x4503, column, None)
            gb.hook_register(115, 0x4214, crossing, None)
        for s in cases:
            events.clear()
            masks.clear()
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            assert m[0xFF4D] & 128, "Double speed required"
            assert [i for i, _ in events] == list(range(len(STAGES))) * 2, s.name
            for draw in range(2):
                start = draw * len(STAGES)
                ticks = [t for _, t in events[start : start + len(STAGES)]]
                spans = [b - a for a, b in zip(ticks[::2], ticks[1::2])]
                spans.append(ticks[-1] - ticks[0])
                assert min(spans) > 0 and sum(spans[:-1]) < spans[-1]
                data[s.name, draw] = dict(zip(FIELDS, spans, strict=True))
                if detail:
                    starts, changes_by_x, rises_by_x = masks[draw]
                    assert [x for x, _ in starts] == list(range(21))
                    assert not rises_by_x - changes_by_x
                    for x, t in starts[:-1]:
                        end = starts[x + 1][1]
                        posts.append(
                            (s.name, draw, x, changes_by_x[x], rises_by_x[x], end - t)
                        )
    finally:
        gb.stop(save=False)
    return data, posts


def totals(group, before, after, keys):
    row = dict(group=group, draws=len(keys))
    for stage in FIELDS:
        a, b = [mean(data[k][stage] for k in keys) for data in (before, after)]
        row[stage + "_before"] = round(a, 2)
        row[stage + "_after"] = round(b, 2)
        row[stage + "_saved_pct"] = round(100 * (1 - b / a), 3)
    return row


def run():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cases = [s for s in shots()[0] if s.background]
    frames, columns = [], []
    manifests = []
    for name, path in bench93.ROMS.items():
        rom = path.read_bytes()
        spans, _ = capture(rom, cases, False)
        checked, posts = capture(rom, cases, True)
        assert spans == checked, (name, "additional hooks changed timing")
        frames.append(spans)
        columns.append(posts)
        manifests.append(
            dict(
                build=name,
                sha256=sha256(rom).hexdigest(),
                draws=len(spans),
                posts=len(posts),
            )
        )
    before, after = frames
    assert before.keys() == after.keys()
    assert len(before) == 246 and len(columns[0]) == len(before) * 20
    grouped = {
        "no_change": [],
        "one_change": [],
        "multiple_changes": [],
        "multiple_rises": [],
    }
    events = Counter()
    rising = Counter()
    for old, new in zip(*columns, strict=True):
        assert old[:-1] == new[:-1], (old, new)
        view, draw, x, changes, rises, elapsed = old
        assert elapsed > 0 and new[-1] > 0
        pair = elapsed, new[-1]
        if changes >= 2:
            grouped["multiple_changes"].append(pair)
            events[view, draw] += 1
        else:
            grouped["one_change" if changes else "no_change"].append(pair)
        if rises >= 2:
            grouped["multiple_rises"].append(pair)
            rising[view, draw] += 1
    by_count = []
    for group, samples in grouped.items():
        a, b = map(mean, zip(*samples))
        by_count.append(
            dict(
                group=group,
                posts=len(samples),
                before=round(a, 2),
                after=round(b, 2),
                saved_pct=round(100 * (1 - b / a), 3),
            )
        )
    summary = []
    for group, ids in (
        ("all", list(before)),
        ("multiple_changes", list(events)),
        ("multiple_rises", list(rising)),
        ("no_multiple_changes", [k for k in before if k not in events]),
        *((s, [k for k in before if k[0] == s]) for s in bench93.SCENES),
    ):
        summary.append(totals(group, before, after, ids))
    details = []
    for k in before:
        item = dict(
            view=k[0],
            draw=k[1] + 1,
            multi_change_posts=events[k],
            multi_rise_posts=rising[k],
        )
        for key in FIELDS:
            item[key + "_before"] = before[k][key]
            item[key + "_after"] = after[k][key]
        details.append(item)
    with bench93.experiment():
        for title, items in (
            ("profile", summary),
            ("profile-columns", by_count),
            ("profile-draws", details),
            ("profile-builds", manifests),
        ):
            bench93.grid.save(title, items)
    print(summary[0])
    print(by_count)


if __name__ == "__main__":
    run()
