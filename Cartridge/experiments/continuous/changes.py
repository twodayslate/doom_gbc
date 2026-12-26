"""Compare changes in the displayed 160 x 112 background during sustained input.

Run with the full-grid paths on PYTHONPATH and one or more ROM basenames.
The harness uses live actors. The decoder excludes the HUD, hardware sprites
and palette-only flashes. Software-composited actors can still affect counts.

scene_fps and max_hold_ms count distinct indexed background changes, with a
hold at each end of the trial. substantial_fps and max_substantial_hold_ms
require >=1% of pixels to differ from the last substantial frame. The
thresholds are diagnostics, not claims about human perception.

For each pair of successive *changed* frames we record the percent of scene
pixels that differ. large_jumps counts pairs changing at least 25% of the
scene. edge_px estimates edge displacement from the mean bidirectional
distance to the nearest matching boundary on the same scanline or column.
We use modal 2 x 2 background indices to suppress fine texture, match the
ordered pair of indices, and cap distances at 16 pixels including missing
edges. This also responds to disocclusion, texture swaps and new detail.
Compare like-for-like art when isolating camera motion. It is not optical flow.

Run with --reversals before the ROM names for a separate temporal check.
Each eligible pixel transition A -> B is counted once if its *next* different
value is A within four or five LCD refreshes, including repeated pages.
The two windows share the same denominator, all transitions except in the
last five refreshes of each trial. The palette columns ignore the two ink
bits, reducing the effect of moving texture. Reversal percent divides by
changed pixels. Reversal pixels per second divides by eligible elapsed time.
Thin features crossing a pixel and legitimate movement can also cause A-B-A.
A stalled scene can score zero, so always inspect scene FPS and holds too.
"""

import sys
from unittest.mock import patch

import numpy as np
from benchmarks import EXTRA, headroom, measure, rom, write_rows
from project import OUT
from sample_walks import WALKS


# Sector 67 stops against geometry on both starts. These trials all sustain
# directional input and cover forward motion, turning, steps, and live combat.
TESTS = [k for k in WALKS if not k.endswith("-67")] + [
    "forward",
    "climb",
    "turn",
    "attack",
]


def boundaries(scene):
    p = np.frombuffer(scene, dtype="u1").reshape(56, 2, 80, 2)
    a, b, c, d = (
        p[:, 0, :, 0],
        p[:, 0, :, 1],
        p[:, 1, :, 0],
        p[:, 1, :, 1],
    )
    # Prefer the first value on a tie. Otherwise one of b,c,d repeats.
    other = np.where((b == c) | (b == d), b, c)
    grid = np.where(
        (a == b) | (a == c) | (a == d) | ((b != c) & (b != d) & (c != d)),
        a,
        other,
    )
    groups = []
    for offset, view in ((0, grid), (56, grid.T)):
        row, x = np.nonzero(view[:, :-1] != view[:, 1:])
        # A stride of 256 separates the 80 possible edge coordinates from
        # the next pair of indices. Cross-group distances always saturate.
        group = ((row + offset) * 32 + view[row, x]) * 32 + view[row, x + 1]
        groups.append(group * 256 + 2 * x)
    return np.sort(np.concatenate(groups))


def edge_shift(first, second):
    def directed(a, b):
        if not len(b):
            return 16 * len(a)
        idx = np.searchsorted(b, a)
        left = abs(b[idx - 1] - a)
        right = abs(b[np.minimum(idx, len(b) - 1)] - a)
        return np.minimum(np.minimum(left, right), 16).sum()

    return (directed(first, second) + directed(second, first)) / max(
        len(first) + len(second), 1
    )


def difference(a, b):
    return 100 * np.mean(np.frombuffer(a, "u1") != np.frombuffer(b, "u1"))


def evaluate(name, data, test):
    with patch.dict(measure.trials, {**EXTRA, **WALKS}):
        g, keys = headroom.init("fast", test, data)
    changed, substantial = [0], [0]
    fractions, shifts = [], []
    r = g.memory
    try:
        page = r[0xFF40] & 8
        last = anchor = measure.bg(g)
        prev = boundaries(last)
        for t in measure.steps(g, keys):
            assert not r[0xCD18], (name, test, t, "overflow")
            if r[0xFF40] & 8 == page:
                continue
            page = r[0xFF40] & 8
            new = measure.bg(g)
            if new == last:
                continue
            changed.append(t)
            if difference(new, anchor) >= 1:
                substantial.append(t)
                anchor = new
            nxt = boundaries(new)
            fractions.append(difference(new, last))
            shifts.append(edge_shift(prev, nxt))
            prev, last = nxt, new
        assert t == len(keys)
        x, y = measure.position(g)[:2]
        yaw = r[0xC197]
    finally:
        g.stop(save=False)

    def rate(times):
        return round((len(times) - 1) * measure.HZ / t, 2)

    def hold(times):
        return round(max(np.diff(times + [t])) * 1000 / measure.HZ)

    def percentile(seq, pct):
        return round(float(np.percentile(seq, pct)), 2) if seq else ""

    return dict(
        name=name,
        test=test,
        ticks=t,
        changes=len(fractions),
        scene_fps=rate(changed),
        max_hold_ms=hold(changed),
        substantial_fps=rate(substantial),
        max_substantial_hold_ms=hold(substantial),
        median_changed_pct=percentile(fractions, 50),
        p95_changed_pct=percentile(fractions, 95),
        large_jumps=sum(d >= 25 for d in fractions),
        median_edge_px=percentile(shifts, 50),
        p95_edge_px=percentile(shifts, 95),
        x=x,
        y=y,
        yaw=yaw,
    )


def reversal_counts(frames):
    """Strict A-B-A. An intervening third index disqualifies the change."""
    before, current = frames[:-6], frames[1:-5]
    pending = before != current
    changes = np.count_nonzero(pending)
    returns = 0
    for lag in range(1, 6):
        later = frames[lag + 1 : lag + 1 + len(current)]
        returns += np.count_nonzero(pending & (later == before))
        if lag == 4:
            quick = returns
        pending &= later == current
    return changes, quick, returns


def reversals(name, data, test):
    with patch.dict(measure.trials, {**EXTRA, **WALKS}):
        g, keys = headroom.init("fast", test, data)
    r = g.memory
    try:
        page = r[0xFF40] & 8
        scans = [measure.bg(g)]
        for t in measure.steps(g, keys):
            assert not r[0xCD18], (name, test, t, "overflow")
            if r[0xFF40] & 8 != page:
                page = r[0xFF40] & 8
                scans.append(measure.bg(g))
            else:
                scans.append(scans[-1])
        assert len(scans) == len(keys) + 1
        x, y = measure.position(g)[:2]
        yaw = r[0xC197]
    finally:
        g.stop(save=False)
    frames = np.frombuffer(b"".join(scans), "u1").reshape(len(scans), -1)
    ticks = len(keys) - 5
    row = dict(name=name, test=test, eligible_ticks=ticks, x=x, y=y, yaw=yaw)
    for prefix, stream in (("", frames), ("palette_", frames >> 2)):
        changes, quick, returns = reversal_counts(stream)
        row[prefix + "changed_pixels"] = changes
        row[prefix + "reversals_4"] = quick
        row[prefix + "reversals_5"] = returns
        row[prefix + "reversal_pct_5"] = (
            round(100 * returns / changes, 3) if changes else ""
        )
        row[prefix + "reversal_pixels_per_s_5"] = round(returns * measure.HZ / ticks, 2)
    return row


if __name__ == "__main__":
    rows = []
    reverse = sys.argv[1:2] == ["--reversals"]
    for name in sys.argv[2 if reverse else 1 :] or ["Relief"]:
        data = rom(name)
        for key in TESTS:
            if reverse:
                rows.append(reversals(name, data, key))
                continue
            row = evaluate(name, data, key)
            rows.append(row)
            print(
                name,
                key,
                row["scene_fps"],
                row["max_hold_ms"],
                row["large_jumps"],
                flush=True,
            )
    csv_name = "continuous-reversals.csv" if reverse else "continuous-changes.csv"
    write_rows(OUT / csv_name, rows)
