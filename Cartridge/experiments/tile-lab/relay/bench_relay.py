"""Measure unmodified game controllers and compare the same cameras on each cartridge.

From Cartridge, use wide/run.sh's PYTHONPATH with experiments/tile-lab/relay
prepended. 'scores' matches the previous 123 fixtures, 'angles' moves the
yaw by three ticks outside the full camera cache. 'time' and 'controls' use
page flips with sound emulation. Only the separate desktop reference needs a host projection hook.
"""

from contextlib import contextmanager
import csv
from dataclasses import replace
from hashlib import sha256
import io
import struct
import sys
from unittest.mock import patch

import numpy as np
from pyboy import PyBoy
from benchmark_combat import REFRESH_HZ
from benchmark_engine import queue_state
from capture90 import shots
import compare_widths
from freeplay import ROUTE
from matched import capture, LANDMARKS
from measure90 import VIEW_SHARED
from precompute import BASE, OUT as WIDE, load
from score import difference
from timing import ROUTES, trace

OUT = WIDE.parent / "relay"
ROMS = {
    "before": BASE,
    "dense160": WIDE / "dense160.gbc",
    "r20": OUT / "r20.gbc",
    "r40": OUT / "r40.gbc",
}
LABELS = {
    "before": "Live 20",
    "dense160": "Cached 160",
    "r20": "Relay 20",
    "r40": "Relay 40",
}


def save(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / (name + ".csv")).open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


@contextmanager
def gallery():
    # Keep the comparison dimensions, colors, captions and PC sampling
    # consistent with the previously published width experiment.
    with (
        patch.object(compare_widths, "OUT", OUT),
        patch.dict(compare_widths.LABELS, LABELS),
    ):
        yield compare_widths.sheet


def scores():
    # Reuse the earlier fixture capture, including validation of pose, eye,
    # door state and full coverage of each background target.
    with (
        gallery() as sheet,
        patch.object(compare_widths, "path", ROMS.__getitem__),
        patch.object(compare_widths, "save", save),
    ):

        def render(buffers, tags, labels, name, scale=2):
            if name == "compact":
                sheet(buffers, ["dense160", "r20", "r40"], labels, name)
            elif name == "before-after":
                sheet(buffers, list(ROMS) + ["pc"], labels, name)
            elif name == "game":
                sheet(buffers, ["dense160", "r20", "r40"], labels, name, scale)
            else:
                sheet(buffers, tags, labels, name, scale)

        with patch.object(compare_widths, "sheet", render):
            compare_widths.run(list(ROMS))


def angles():
    # Reject any position + heading in the directory, regardless of grid,
    # sector heights or eye. The rotated views cannot use PC masks or pixels.
    directory = {struct.unpack_from("<HHB", key) for key in load(WIDE / "full")}
    audit = [s for s in shots()[0] if s.background]
    assert len(audit) == 123
    posed = []
    captions = {}
    with (WIDE / "full/candidates.csv").open() as fp:
        fixed = [r for r in csv.DictReader(fp) if r["group"] == "audit"]
    for i, (s, row) in enumerate(zip(audit, fixed, strict=True)):
        x, y, yaw = map(int, [row["x"], row["y"], row["yaw"]])
        assert (x, y, yaw) in directory and yaw == s.camera[2]
        new = (yaw + 3) % 256
        if (x, y, new) in directory:
            continue
        posed.append(replace(s, camera=(*s.camera[:2], new, *s.camera[3:])))
        if i < 7:
            captions[s.name] = LANDMARKS[i + 1] + "   +4.2°"
    references, poses = capture(BASE, posed, desktop=True)
    detail = []
    frames = {"desktop": references}
    summary = []
    for name, file in ROMS.items():
        actual, other = capture(file, posed)
        assert poses == other
        frames[name] = actual
        counts = []
        for s in posed:
            x, y, yaw = poses[s.name][:3]
            assert (x, y, yaw) not in directory
            delta = difference(references[s.name], actual[s.name])
            counts.append((int((delta <= 2).sum()), int((delta == 0).sum())))
            detail.append(
                dict(
                    build=name,
                    view=s.name,
                    x=x,
                    y=y,
                    yaw=yaw,
                    match=counts[-1][0],
                    exact=counts[-1][1],
                    samples=delta.size,
                )
            )
        samples = len(counts) * 160 * 112
        close, exact = np.sum(counts, axis=0)
        summary.append(
            dict(
                build=name,
                views=len(counts),
                desktop=round(100 * int(close) / samples, 4),
                exact=round(100 * int(exact) / samples, 4),
            )
        )
    print(summary, flush=True)
    save("angles", summary)
    save("angles-views", detail)
    with (
        gallery() as sheet,
        patch.dict(compare_widths.LABELS, {"dense160": "160 cache miss"}),
    ):
        sheet(frames, list(ROMS) + ["desktop"], list(captions.items()), "angles")


def time():
    rows = []
    for tag, file in ROMS.items():
        data = file.read_bytes()
        for route in ROUTES:
            # The untimed observer variant of trace() uses known addresses.
            # Keep it disabled for all four ROMs.
            row, _ = trace(data, route, False)
            fps = row.pop("world_fps")
            rows.append(dict(build=tag, route=route, fps=fps, **row))
        print(
            tag, [(r["route"], r["fps"]) for r in rows if r["build"] == tag], flush=True
        )
    save("timing", rows)


def controls(tag, record=False):
    # No scripted pose or filtered actor setup. Boot from power-on and
    # retain the complete previous input state across all five segments.
    gb = PyBoy(
        io.BytesIO(ROMS[tag].read_bytes()), window="null", sound_emulated=True, cgb=True
    )
    try:
        gb.set_emulation_speed(0)
        gb.tick(240, True)
        gb.button("start", delay=9)
        gb.tick(249, True)
        m = gb.memory
        assert m[0xC1A4] == 1 and m[0xC2FF] == VIEW_SHARED
        held = set()
        for i, (keys, n) in enumerate(ROUTE, 1):
            for key in sorted(held - set(keys)):
                gb.button_release(key)
            for key in sorted(set(keys) - held):
                gb.button_press(key)
            held = set(keys)
            page = m[0xFF40] & 8
            flips = 0
            screens = []
            for _ in range(n):
                gb.tick(1, True)
                new = m[0xFF40] & 8
                flips += new != page
                page = new
                if record:
                    screens.append(gb.screen.image.convert("RGB").copy())
            assert m[0xC1A4] == 1 and m[0xC2FF] == VIEW_SHARED
            overflow = queue_state(gb)["overflow"]
            assert not overflow, (tag, i, overflow)
            yield (
                dict(
                    build=tag,
                    step=i,
                    keys="+".join(keys),
                    refreshes=n,
                    flips=flips,
                    fps=round(flips * REFRESH_HZ / n, 3),
                    overflow=overflow,
                ),
                screens,
            )
    finally:
        gb.stop(save=False)


def boot():
    details = []
    totals = []
    for tag in ROMS:
        runs = [r for r, _ in controls(tag)]
        assert runs == [r for r, _ in controls(tag)]
        details.extend(runs)
        n = sum(r["refreshes"] for r in runs)
        flips = sum(r["flips"] for r in runs)
        totals.append(
            dict(
                build=tag,
                refreshes=n,
                flips=flips,
                fps=round(flips * REFRESH_HZ / n, 3),
            )
        )
    print(totals, flush=True)
    save("controls", details)
    save("continuous", totals)


def signature():
    return [
        dict(
            build=tag,
            size=file.stat().st_size,
            sha256=sha256(file.read_bytes()).hexdigest(),
        )
        for tag, file in ROMS.items()
    ]


def run(args):
    tasks = {"controls": boot, "time": time, "scores": scores, "angles": angles}
    start = signature()
    OUT.mkdir(parents=True, exist_ok=True)
    for task in args or tasks:
        print(task, flush=True)
        tasks[task]()
    assert start == signature(), "Build changed during measurement"
    save("builds", start)


if __name__ == "__main__":
    run(sys.argv[1:])
