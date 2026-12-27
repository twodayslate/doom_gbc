"""Repeat the v119 camera and timing protocol and measure oblique warning stripes."""

import argparse
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

import bench119 as prior
from columns102 import save

OUT = prior.OUT.parent / "shutters"
ROMS = {"before": prior.OUT / "doors.gbc", "after": OUT / "shutters.gbc"}

# Center and oblique headings from the v119 angle sheet. Each position has
# a normal distance of 82 units to one leaf, with the eye 41 above its sill.
SIDES = {
    4: ((2254, 476, 0, 14), (2434, 476, 128, 114)),
    76: ((3828, 1934, 64, 78), (3828, 2114, 192, 178)),
    81: ((3828, 2542, 64, 78), (3828, 2722, 192, 178)),
}


def opening(tag, watched):
    """As in v119, time real flips and match the displayed LCD one tick later.

    Collect the first emitted door span of each raster pass. Two passes can
    correspond to one dispatch and the next dispatch can precede this flip.
    """
    c = prior.grid.camera(ROMS[tag].read_bytes())
    try:
        gb = c.view(*prior.START, prior.grid.VIEW_SHARED)
        m = gb.memory
        heights, flips = [], []
        first = False

        def dispatch(event):
            if event != "probe":
                assert event == "grid"
                heights.append(set())

        def watch(draw):
            nonlocal first
            if draw:
                first = True
            elif first:
                r = gb.register_file
                heights[-1].add(8 * (r.A - 128) + r.B)
                first = False

        if watched:
            prior.surface.columns.watch(gb, tag, dispatch)
            gb.hook_register(115, 0x4098, watch, True)
            gb.hook_register(115, 0x4573, watch, False)
        page = m[0xFF40] & 8
        assert m[0xC521] == 0
        images = [gb.screen.ndarray[:, :, :3].copy()]
        gb.button_press("b")
        for tick in range(1, 121):
            if tick == 17:
                gb.button_release("b")
            gb.tick(1, True)
            if flips and flips[-1] == tick - 1:
                images.append(gb.screen.ndarray[:, :, :3].copy())
            if m[0xFF40] & 8 != page:
                flips.append(tick)
                page ^= 8
            assert not prior.queue_state(gb)["overflow"]
        assert (*prior.position(gb), m[0xC197]) == prior.START
        assert m[0xC521] == 8 and len(images) == 1 + len(flips)
        # A fractional update can submit the still-closed pose a second time.
        # Keep all raw flips for auditing, but do not count them as motion.
        frames = np.stack(images)
        world = frames[:, :112]
        changes = (world[1:] != world[:-1]).any(-1).sum((1, 2))
        visible = [0, *(np.flatnonzero(changes) + 1)]
        if watched:
            assert len(heights) == len(flips) and all(len(s) == 1 for s in heights), (
                heights
            )
            lifts = [0] + [s.pop() for s in heights]
            assert lifts[-1] == 64 and (np.diff(lifts) >= 0).all(), lifts
            if tag == "before":
                assert lifts == list(range(0, 65, 8))
            raw = [
                dict(
                    flip=i,
                    height=h,
                    visible_refresh=flips[i - 1] + 1 if i else 0,
                    changed_pixels=int(changes[i - 1]) if i else 0,
                )
                for i, h in enumerate(lifts)
            ]
            save(OUT / tag / "raw-lifts.csv", raw)
            steps = [dict(frame=j, **raw[k]) for j, k in enumerate(visible)]
            assert steps[-1]["height"] == 64
            assert (np.diff([s["height"] for s in steps]) > 0).all(), steps
            save(OUT / tag / "lifts.csv", steps)
        return [flips[k - 1] for k in visible[1:]], frames[visible]
    finally:
        c.gb.stop(save=False)


def animation(timing):
    """Match by rendered height, not flip number, if intermediate frames differ."""
    sheet, write = prior.page((1704, 833), "Hangar    /    Pressing B to lift the door")
    write(1684, 18, "Game Boy Color     ·     Live LCD captures", prior.MUTED, 21, "ra")
    for j, (tag, color) in enumerate(
        zip(ROMS, (prior.BEFORE, prior.AFTER), strict=True)
    ):
        frames = np.load(OUT / tag / "opening.npy")
        lifts = prior.surface.read(tag + "/lifts")
        row = timing["opening"][tag][0]
        assert len(frames) == len(lifts) == 1 + int(row["flips"])
        y = 72 + j * 356
        write(20, y, tag.title(), color, 23)
        write(
            1684,
            y,
            f"{row['fps']} FPS     /     {row['flips']} distinct updates in {row['refreshes']} refreshes",
            color,
            21,
            "ra",
        )
        for i, target in enumerate((0, 8, 24, 40, 64)):
            x = 20 + 336 * i
            step = min(lifts, key=lambda s: abs(int(s["height"]) - target))
            pic = Image.fromarray(frames[int(step["frame"])])
            sheet.paste(pic.resize((320, 288), Image.Resampling.NEAREST), (x, y + 38))
            write(
                x,
                y + 331,
                "Before use"
                if not target
                else f"Height {step['height']}    ·    refresh {step['visible_refresh']}",
                prior.MUTED,
                18,
            )
    write(
        20,
        798,
        "Nearest measured opening heights in world units. Each LCD frame appears one refresh after its page flip. FPS includes input delay.",
        prior.MUTED,
        19,
    )
    sheet.save(OUT / "opening.png")


def centers(gb):
    """Read the live VRAM tile selector, then measure amber pixels on LCD."""
    m = gb.memory
    p = 0x9800 + 128 * (m[0xFF40] & 8)
    t, a = (np.array(m[i, p : p + 14 * 32]).reshape(14, 32)[:, :20] for i in (0, 1))
    band = (a & 15 == 15) & (t == 236)
    assert band.sum(0).max() <= 1
    y, x = np.where(band.T)[::-1]
    screen = gb.screen.ndarray[:112, :, :3].reshape(14, 8, 20, 8, 3)
    amber = (screen[y, :, x] == [184, 128, 80]).all(-1)
    assert (amber.sum((1, 2)) == 20).all()
    row = amber.sum(2) @ (np.arange(8) + 0.5) / 20
    assert np.isin(row, [2.5, 5.5]).all()
    return x, 8 * y + row


def stripe_summary(tag, sample, keys):
    """Compare neighboring columns only within a single face and camera."""
    keys = sorted(keys)
    poses = len(SIDES) * 2 * 7
    groups = len({k[:-1] for k in keys})
    adjacent = [p[:-1] == q[:-1] and p[-1] + 1 == q[-1] for p, q in zip(keys, keys[1:])]
    center, error = np.array([sample[k] for k in keys]).T
    jumps = np.diff(center)[adjacent]
    residuals = np.diff(error)[adjacent]
    return dict(
        build=tag,
        poses=poses,
        blank=poses - groups,
        columns=len(keys),
        gaps=len(keys) - groups - len(jumps),
        neighbor_pairs=len(jumps),
        steep=int((np.abs(jumps) >= 8).sum()),
        max_step=float(np.abs(jumps).max()),
        y_mae=round(float(np.abs(error).mean()), 4),
        step_mae=round(float(np.abs(residuals).mean()), 4),
    )


def slopes(path, tag="trial", samples=None):
    """Sample both faces of the three striped doors, isolating one at a time.

    Project the stripe center at seven units above the sill (height 4..10)
    to the center of each observed tile column. Keep gaps out of step counts.
    """
    c = prior.grid.camera(Path(path).read_bytes())
    gb = c.gb
    m = gb.memory
    events, rows = [], []
    sample = {}
    prior.surface.columns.watch(gb, tag, events.append)
    try:
        for sector, sides in SIDES.items():
            opened = tuple(i for i in (*SIDES, 68) if i != sector)
            for side, (x, y, normal, oblique) in enumerate(sides):
                for yaw in range(oblique - 6, oblique + 7, 2):
                    events.clear()
                    c.view(
                        x,
                        y,
                        yaw,
                        prior.grid.VIEW_SHARED,
                        opened=opened,
                        hidden=range(c.m.objects),
                    )
                    gb.tick(6, True)
                    m[0xFF40] &= ~2
                    gb.tick(1, True)
                    assert (*prior.position(gb), m[0xC197]) == (x, y, yaw)
                    assert events == ["probe", "grid"] * 2
                    assert m[0xC2D9] == m[0xC500 + sector * 8] == m[0xC501 + sector * 8]
                    col, actual = centers(gb)
                    angle = (yaw - normal) * np.pi / 128
                    axis = np.cos(angle) - ((8 * col + 4 - 80) / 80) * np.sin(angle)
                    expected = 56 + (160 * 112 / 168) * (41 - 7) * axis / 82
                    error = actual - expected
                    neighbors = np.diff(col) == 1
                    step = np.diff(actual)[neighbors]
                    residual = np.diff(error)[neighbors]
                    for k, v, e in zip(col, actual, error, strict=True):
                        sample[sector, side, yaw, k] = v, e
                    rows.append(
                        dict(
                            build=tag,
                            sector=sector,
                            side=side,
                            x=x,
                            y=y,
                            yaw=yaw,
                            columns=len(col),
                            gaps=int(np.sum(~neighbors)),
                            neighbor_pairs=len(step),
                            steep=int((abs(step) >= 8).sum()),
                            max_step=float(abs(step).max(initial=0)),
                            y_mae=round(float(abs(error).mean()), 4)
                            if len(col)
                            else "",
                            step_mae=round(float(abs(residual).mean()), 4)
                            if len(step)
                            else "",
                            centers=" ".join(
                                f"{k}={v:.1f}" for k, v in zip(col, actual, strict=True)
                            ),
                        )
                    )
    finally:
        gb.stop(save=False)
    summary = stripe_summary(tag, sample, sample.keys())
    assert len(rows) == summary["poses"] == 42
    for key in ("columns", "gaps", "neighbor_pairs", "steep"):
        assert sum(r[key] for r in rows) == summary[key]
    if samples is not None:
        samples[tag] = sample
    return summary, rows


def stripes():
    reports = []
    poses = []
    samples = {}
    for tag, path in ROMS.items():
        summary, rows = slopes(path, tag, samples)
        reports.append(summary)
        poses.extend(rows)
        print(summary, flush=True)
    save(OUT / "stripes.csv", reports)
    save(OUT / "slopes.csv", poses)
    common = samples["before"].keys() & samples["after"].keys()
    matched = [stripe_summary(tag, sample, common) for tag, sample in samples.items()]
    save(OUT / "matched-stripes.csv", matched)
    print("Common stripe columns", matched, flush=True)


def run(task):
    with patch.multiple(
        prior, OUT=OUT, ROMS=ROMS, opening=opening, animation=animation
    ):
        if task != "stripes":
            prior.run(task)
            if task in ("all", "report"):
                import csv

                raw = []
                for tag in ROMS:
                    with (OUT / tag / "raw-lifts.csv").open() as f:
                        raw.extend(dict(build=tag, **row) for row in csv.DictReader(f))
                save(OUT / "lifts.csv", raw)
        if task in ("stripes", "all", "report"):
            stripes()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "task", choices=("all", "scores", "time", "report", "stripes", *ROMS)
    )
    run(cli.parse_args().task)
