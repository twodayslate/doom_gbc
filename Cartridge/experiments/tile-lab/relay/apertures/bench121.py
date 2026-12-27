"""Compare aperture costs at all eight approaches, including normal gameplay."""

import argparse
from hashlib import sha256
from unittest.mock import patch

import bench119 as base
import bench120
import numpy as np
from columns102 import save
from lifts120 import HZ, POSES
from PIL import Image

OUT = bench120.OUT.parent / "apertures"
ROMS = {"before": bench120.ROMS["after"], "after": OUT / "apertures.gbc"}


def use_cost():
    """Time use(1), then use(0) on the first redraw after pressing B.

    These hooks bracket use itself in the calling bank. The measured
    interval includes the live visibility check, even for the fast path.
    """
    rows = []
    for tag, path in ROMS.items():
        c = base.grid.camera(path.read_bytes())
        g = c.gb
        events = []

        def record(start):
            # A restored camera can still be finishing the preceding redraw.
            if not events and not (start and g.register_file.A == 1):
                return
            events.append((start, g._cycles(), g.register_file.A, g.memory[0xC292]))

        try:
            g.hook_register(238, 0x65C2, record, True)
            g.hook_register(238, 0x67ED, record, False)
            for sector, cameras in POSES.items():
                for side, pose in enumerate(cameras):
                    c.view(*pose, base.grid.VIEW_SHARED)
                    events.clear()
                    g.button("b", delay=16)
                    for _ in range(60):
                        g.tick(1, False)
                        if len(events) >= 4:
                            break
                    first, used, query, done = events[:4]
                    assert first[0] and not used[0] and query[0] and not done[0], (
                        tag,
                        sector,
                        side,
                        events,
                    )
                    assert first[2] == done[3] == 1 and query[2] == 0
                    rows.append(
                        dict(
                            build=tag,
                            sector=sector,
                            side=side,
                            activate=used[1] - first[1],
                            redraw=done[1] - query[1],
                        )
                    )
        finally:
            g.stop(save=False)
    save(OUT / "use-cycles.csv", rows)


def poses(data, tag, watch):
    """Replay B from freshly loaded cameras. Setups mirror v120 exactly.

    The optional watch samples mover state at dispatch. Neither speed nor
    captures depend on any of the projection or tile routines being called.
    """
    c = base.grid.camera(data)
    g = c.gb
    m = g.memory
    heights = []

    def dispatch(event):
        if event != "probe":
            # Simulation is on an eight-unit grid. Each elapsed command
            # can advance the rendering fraction by two more world units.
            level = (m[addr + 1] - m[addr]) % 256
            heights.append(min(64, 8 * level + 2 * (m[0xCDC9] % 4)))

    try:
        if watch:
            base.surface.columns.watch(g, tag, dispatch)
        for isolated in (False, True):
            for sector, cameras in POSES.items():
                addr = 0xC500 + sector * 8
                for side, pose in enumerate(cameras):
                    args = {}
                    if isolated:
                        args.update(
                            opened=tuple(i for i in POSES if i != sector),
                            hidden=range(c.m.objects),
                        )
                    c.view(*pose, base.grid.VIEW_SHARED, **args)
                    page = m[0xFF40] & 8
                    assert m[addr + 1] == m[addr]
                    if isolated:
                        m[0xFF40] &= ~2
                        g.tick(1, True)
                    heights.clear()
                    flips = []
                    frames = [g.screen.ndarray[:, :, :3].copy()]
                    g.button_press("b")
                    for tick in range(1, 121):
                        if tick == 17:
                            g.button_release("b")
                        if isolated:
                            m[0xFF40] &= ~2
                        g.tick(1, True)
                        assert not base.queue_state(g)["overflow"]
                        if flips and flips[-1] == tick - 1:
                            frames.append(g.screen.ndarray[:, :, :3].copy())
                        if m[0xFF40] & 8 != page:
                            page ^= 8
                            flips.append(tick)
                    assert (m[addr + 1] - m[addr]) % 256 == 8
                    assert (*base.position(g), m[0xC197]) == pose
                    assert len(frames) == 1 + len(flips) and flips
                    if watch:
                        assert len(heights) == len(flips) and 64 in heights, (
                            sector,
                            pose,
                            heights,
                            flips,
                        )
                    key = ("isolated" if isolated else "actors", sector, side)
                    yield key, (flips, np.stack(frames), [0, *heights])
    finally:
        g.stop(save=False)


def doors(tag):
    """Count only visible playfield changes at increasing lift heights."""
    folder = OUT / tag
    folder.mkdir(parents=True, exist_ok=True)
    data = ROMS[tag].read_bytes()
    fingerprint = sha256(data).hexdigest()
    trials = dict(poses(data, tag, False))
    records, steps, images = [], [], {}
    for key, (flips, frames, heights) in poses(data, tag, True):
        plain, raw, _ = trials[key]
        assert plain == flips and np.array_equal(frames, raw)
        mode, sector, side = key
        x, y, yaw = POSES[sector][side]
        i = heights.index(64)
        elapsed = flips[i - 1]
        assert (np.diff(heights[: i + 1]) >= 0).all()
        world = frames[:, :112]
        diffs = (world[1:] != world[:-1]).any(-1).sum((1, 2))
        changed = (diffs > 0) & (np.diff(heights) > 0)
        visible = [
            t for t, update in zip(flips[:i], changed[:i], strict=True) if update
        ]
        assert visible
        meta = dict(build=tag, mode=mode, sector=sector, side=side, x=x, y=y, yaw=yaw)
        images[f"{mode}-{sector}-{side}"] = frames
        for j, t in enumerate([0, *flips]):
            steps.append(
                dict(
                    **meta,
                    frame=j,
                    lift=heights[j],
                    flip=t,
                    lcd=t + 1 if j else 0,
                    changed_pixels=int(diffs[j - 1]) if j else 0,
                    counted=int(0 < j <= i and changed[j - 1]),
                )
            )
        row = dict(
            **meta,
            flips=i,
            changes=len(visible),
            first_lcd=visible[0] + 1,
            last_flip=elapsed,
            fps=round(HZ * len(visible) / elapsed, 3),
            lcd_fps=round(HZ * len(visible) / (elapsed + 1), 3),
            later_flips=len(flips) - i,
            change_flips=" ".join(map(str, visible)),
            sha256=fingerprint,
        )
        records.append(row)
        if mode == "actors" and (x, y, yaw) == base.START:
            save(
                folder / "opening.csv",
                [
                    dict(
                        build=tag,
                        flips=len(visible),
                        refreshes=elapsed,
                        fps=row["fps"],
                        first_visible_refresh=visible[0] + 1,
                        last_visible_refresh=elapsed + 1,
                        flip_refreshes=row["change_flips"],
                    )
                ],
            )
        print(tag, mode, sector, side, row["fps"], visible, flush=True)
    assert (
        len(records) == 16 and sha256(ROMS[tag].read_bytes()).hexdigest() == fingerprint
    )
    save(folder / "approaches.csv", records)
    save(folder / "lifts.csv", steps)
    np.savez_compressed(folder / "doors.npz", **images)


def motion_sheets(timing):
    """Show actual LCD frames, with one timing tick per distinct lift update."""
    records = {}
    for name in ("approaches", "lifts"):
        rows = [r for tag in ROMS for r in base.surface.read(tag + "/" + name)]
        base.grid.save(name, rows)
        records[name] = rows

    traces, index, screens = {}, {}, {}

    def key(r):
        return r["build"], r["mode"], int(r["sector"]), int(r["side"])

    for r in records["lifts"]:
        traces.setdefault(key(r), []).append(r)
    for r in records["approaches"]:
        tag = r["build"]
        assert r["sha256"] == sha256(ROMS[tag].read_bytes()).hexdigest()
        index[key(r)] = r
    assert len(traces) == len(index) == 32
    for tag in ROMS:
        with np.load(OUT / tag / "doors.npz") as f:
            screens[tag] = dict(f)
        assert timing["opening"][tag][0]["fps"] == index[tag, "actors", 4, 0]["fps"]

    # Compare just the same pose, neighboring doors and commanded height.
    # Exclude actors, HUD and gun. Combat can follow a different clock.
    checks = []
    for sector in POSES:
        for side in (0, 1):
            seen = {}
            for tag in ROMS:
                frames = screens[tag][f"isolated-{sector}-{side}"]
                seen[tag] = {}
                for step in traces[tag, "isolated", sector, side]:
                    seen[tag].setdefault(
                        int(step["lift"]), frames[int(step["frame"]), :112]
                    )
            for level in sorted(seen["before"].keys() & seen["after"].keys()):
                a, b = (seen[tag][level] for tag in ROMS)
                checks.append(
                    dict(
                        sector=sector,
                        side=side,
                        lift=level,
                        changed_pixels=int((a != b).any(-1).sum()),
                        pixels=160 * 112,
                    )
                )
    base.grid.save("matched-lifts", checks)
    print(
        "Matching isolated heights",
        len(checks),
        "changed",
        sum(bool(r["changed_pixels"]) for r in checks),
        flush=True,
    )
    for mode, name, panels, title in (
        ("actors", "opening", ((4, 0), (76, 0)), "Controller play"),
        ("isolated", "isolated", ((76, 0), (81, 1)), "Isolated doors"),
    ):
        sheet, write = base.page((1704, 1710), "Hangar    /    " + title)
        write(
            1684,
            18,
            "Game Boy Color     ·     B to open     ·     Timed LCD captures",
            base.MUTED,
            21,
            "ra",
        )
        for i, (sector, side) in enumerate(panels):
            x0, y0, yaw = POSES[sector][side]
            y = 71 + 791 * i
            write(
                20,
                y,
                f"Sector {sector}     ·     ({x0}, {y0})     ·     heading {yaw}",
                base.PC,
                23,
            )
            write(
                1684,
                y,
                "Distinct moving frames from input to final page flip",
                base.MUTED,
                20,
                "ra",
            )
            for j, (tag, color) in enumerate(
                zip(ROMS, (base.BEFORE, base.AFTER), strict=True)
            ):
                z = y + 42 + 373 * j
                k = tag, mode, sector, side
                row = index[k]
                frames = screens[tag][f"{mode}-{sector}-{side}"]
                write(20, z, tag.title(), color, 23)
                write(
                    1684,
                    z,
                    f"{float(row['fps']):.2f} FPS     /     {row['changes']} updates in {row['last_flip']} refreshes     /     first change on refresh {row['first_lcd']}",
                    color,
                    22,
                    "ra",
                )
                # Pick the initial, first changed, intermediate and fully open
                # displays. Include the actual height and visible refresh.
                seq = traces[k]
                moving = [r for r in seq if int(r["counted"])]
                targets = [seq[0], moving[0]]
                for height in (24, 44):
                    targets.append(
                        min(moving, key=lambda r: abs(height - int(r["lift"])))
                    )
                targets.append(next(r for r in seq if int(r["lift"]) == 64))
                for n, t in enumerate(targets):
                    x = 20 + 336 * n
                    pic = Image.fromarray(frames[int(t["frame"])])
                    sheet.paste(
                        pic.resize((320, 288), Image.Resampling.NEAREST), (x, z + 35)
                    )
                    write(
                        x,
                        z + 328,
                        "Before B"
                        if not n
                        else f"Lift {t['lift']}    ·    refresh {t['lcd']}",
                        base.MUTED,
                        19,
                    )
        note = (
            "Actors, weapon, normal neighboring doors and both caches enabled."
            if mode == "actors"
            else "Actors and hardware sprites hidden. Other doors held open."
        )
        write(
            20,
            1656,
            note + " The LCD shows each page one refresh after its flip.",
            base.MUTED,
            19,
        )
        sheet.save(OUT / (name + ".png"))


def compare():
    with (
        patch.multiple(base.grid, OUT=OUT, ROMS=ROMS),
        patch.object(base.surface, "OUT", OUT),
    ):
        timing, poses = base.measured()
        cases = base.scenes()
        frames, targets, views, accuracy = base.measure_images(cases, poses)
        base.summarize(timing, views, accuracy)
        static = []
        for test in base.TESTS:
            for s in cases:
                before, after = (frames[test, t][s.name] for t in ROMS)
                static.append(
                    dict(
                        test=test,
                        view=s.name,
                        changed_pixels=int((before != after).any(-1).sum()),
                        pixels=160 * 112,
                    )
                )
        base.grid.save("matched-static", static)
        print(
            "Matched static",
            len(static),
            "changed",
            sum(bool(r["changed_pixels"]) for r in static),
            flush=True,
        )
        names = (base.DOOR, base.OPEN, "entrance")
        base.comparison(frames, targets, views, cases, names, "doors.png")
        base.comparison(frames, targets, views, cases, names, "pc-native.png", True)
        base.comparison(
            frames,
            targets,
            views,
            cases,
            tuple(k for k in base.SCENES if k not in names),
            "rooms.png",
        )
        motion_sheets(timing)


def run(task):
    with patch.multiple(base, OUT=OUT, ROMS=ROMS):
        if task in ("use", "all"):
            use_cost()
        for tag in ROMS:
            if task in ("scores", "all", tag):
                base.capture(tag)
            if task in ("time", "all", tag):
                with base.experiment(tag, "time"):
                    base.grid.time()
                    base.grid.boot()
            if task in ("motion", "all", tag):
                doors(tag)
        if task in ("report", "all"):
            compare()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "task", choices=("scores", "time", "motion", "report", "use", "all", *ROMS)
    )
    run(cli.parse_args().task)
