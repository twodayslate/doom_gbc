"""Measure two cartridge renditions of the Hangar against the same PC captures.

Run "before" and "after" in either order followed by "report", or use "all".
The emulator disables the primary directory only for forced grid comparisons.
All timings and the opening sequence keep both lookup paths enabled.
"""

import argparse
from contextlib import contextmanager
from statistics import mean
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import bench117 as widths
import bench91 as surface
import compare_grid90 as grid
from benchmark_engine import queue_state
from compare_fast_views import font
from score import difference, pair
from test_episode_consistency import position
from views116 import SCENES

OUT = grid.WIDE.parent / "doors"
ROMS = {"before": OUT.parent / "density/both.gbc", "after": OUT / "doors.gbc"}
TESTS = {"cached": "Primary", "forced": "Relay"}
DOOR = "door-closed"
OPEN = "door-open"
START = (2292, 496, 0)


@contextmanager
def experiment(tag, task):
    with (
        patch.multiple(
            surface,
            OUT=OUT / tag,
            ROMS={tag: ROMS[tag]},
            LABELS={tag: tag.title()},
        ),
        surface.experiment(),
    ):
        signature = grid.signature()
        yield
        assert signature == grid.signature()
        grid.save("builds-" + task, signature)


def opening(tag, watched):
    """Count completed LCD page changes from B press to the eighth door step.

    The sector can advance to step N+1 before page N is shown. Record the
    height on dispatch and use its FIFO position to identify the matching flip.
    The new page is visible on the LCD one refresh after its vblank flip.
    """
    c = grid.camera(ROMS[tag].read_bytes())
    try:
        gb = c.view(*START, grid.VIEW_SHARED)
        m = gb.memory
        events, flips = [], []
        if watched:
            grid.watch(gb, tag, lambda k: events.append((k, m[0xC521])))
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
            assert not queue_state(gb)["overflow"]
        assert (*position(gb), m[0xC197]) == START
        assert m[0xC521] == 8 and len(flips) == 8 and len(images) == 9, flips
        if watched:
            assert [h for k, h in events if k != "probe"] == list(range(1, 9))
            assert all(k == "grid" for k, _ in events if k != "probe")
        return flips, np.stack(images)
    finally:
        c.gb.stop(save=False)


def time(tag):
    with experiment(tag, "time"):
        grid.time()
        grid.boot()
        flips, frames = opening(tag, False)
        checked, observed = opening(tag, True)
        assert flips == checked and np.array_equal(frames, observed)
        np.save(grid.OUT / "opening.npy", frames)
        row = dict(
            build=tag,
            flips=len(flips),
            refreshes=flips[-1],
            fps=round(len(flips) * grid.REFRESH_HZ / flips[-1], 3),
            first_visible_refresh=flips[0] + 1,
            last_visible_refresh=flips[-1] + 1,
            flip_refreshes=" ".join(map(str, flips)),
        )
        print("B opening", row, flush=True)
        grid.save("opening", [row])


def scenes():
    cases = [s for s in grid.shots()[0] if s.background]
    assert len(cases) == len({s.name for s in cases}) == 123
    return cases


def capture(tag):
    cases = scenes()
    with experiment(tag, "scores"):
        rows = []
        for test in TESTS:
            frames, poses, paths = grid.capture(tag, cases, test)
            for s in cases:
                key = s.name
                x, y, yaw = poses[key][:3]
                wide = test == "cached"
                assert paths[key] == dict(wide=2 * wide, grid=2 * (not wide), live=0)
                rows.append(
                    dict(
                        build=tag, test=test, view=key, x=x, y=y, yaw=yaw, **paths[key]
                    )
                )
            np.savez_compressed(
                grid.OUT / (test + ".npz"), **{s.name: frames[s.name] for s in cases}
            )
        grid.save("poses", rows)


def measured():
    """Join independent timing and capture runs only for identical ROMs and poses."""
    stamp = grid.signature()
    summary = {}
    poses = {}
    for task in ("scores", "time"):
        fingerprints = [
            dict(r, size=int(r["size"]))
            for tag in ROMS
            for r in surface.read(tag + "/builds-" + task)
        ]
        assert stamp == fingerprints, f"Rerun {task} for this pair of cartridges"
    grid.save("builds", stamp)
    for name in ("timing", "controls", "continuous", "opening"):
        summary[name] = {tag: surface.read(tag + "/" + name) for tag in ROMS}
        grid.save(name, sum(summary[name].values(), []))
    for tag in ROMS:
        p = surface.read(tag + "/poses")
        assert len(p) == 246
        for row in p:
            assert row.pop("build") == tag
            key = row["test"], row["view"]
            assert poses.setdefault(key, row) == row
    assert len(poses) == 246
    return summary, poses


def measure_images(cases, poses):
    blank = np.zeros((112, 160, 3), "u1")
    targets = {
        target: {s.name: pair(s.pc, blank, mode)[0] for s in cases}
        for target, mode in (("pc4", "pc-4x4"), ("pc", "native"))
    }
    # At this frontal camera the sole flat, front-facing wall is the door.
    # PC orientation labels distinguish that surface from perpendicular returns.
    closed = next(s for s in cases if s.name == DOOR)
    labels = Image.fromarray(closed.labels).resize((160, 112), Image.Resampling.NEAREST)
    face = np.asarray(labels) == 4
    assert np.array_equal(
        face, np.repeat(np.isin(np.arange(160), range(13, 147))[None, :], 112, axis=0)
    )
    assert (np.asarray(labels)[~face] == 5).all()
    frames, views, accuracy, regions = {}, [], [], []
    for test in TESTS:
        for tag in ROMS:
            with np.load(OUT / tag / (test + ".npz")) as f:
                actual = frames[test, tag] = dict(f)
            assert len(actual) == 123
            for target, ref in targets.items():
                overall = grid.matched.scores(cases, ref, actual, tag)
                accuracy.append(dict(test=test, target=target, **overall))
                for s in cases:
                    key = s.name
                    diff = difference(ref[key], actual[key])
                    row = dict(build=tag, target=target, **poses[test, key])
                    views.append(dict(**row, **stats(diff)))
                    if key == DOOR:
                        for name, mask in (("face", face), ("sides", ~face)):
                            regions.append(
                                dict(**row, region=name, **stats(diff[mask]))
                            )
    grid.save("accuracy", accuracy)
    grid.save("views", views)
    grid.save("regions", regions)
    return frames, targets, views, accuracy


def stats(diff):
    return dict(
        pixels=diff.size,
        agreement=round(100 * int((diff <= 2).sum()) / diff.size, 4),
        exact=float(round(100 * (diff == 0).mean(), 4)),
    )


def summarize(timing, views, accuracy):
    summary = []
    for test in TESTS:
        cards = {}
        for tag in ROMS:
            paths = {r["route"]: float(r["fps"]) for r in timing["timing"][tag]}
            assert paths.keys() == grid.ROUTES.keys()
            by_mode = [
                fps
                for k, fps in paths.items()
                if (k in widths.ROUTES) == (test == "forced")
            ]
            assert len(by_mode) == 6
            index = {
                r["view"]: r
                for r in views
                if r["target"] == "pc4" and r["test"] == test and r["build"] == tag
            }
            cards[tag] = index
            (overall,) = [
                r
                for r in accuracy
                if r["test"] == test and r["build"] == tag and r["target"] == "pc4"
            ]
            summary.append(
                dict(
                    test=test,
                    build=tag,
                    closed=index[DOOR]["agreement"],
                    closed_exact=index[DOOR]["exact"],
                    opened=index[OPEN]["agreement"],
                    opened_exact=index[OPEN]["exact"],
                    all_123=overall["agreement"],
                    all_exact=overall["exact"],
                    six_route_fps=round(mean(by_mode), 5),
                    continuous_fps=timing["continuous"][tag][0]["fps"],
                    opening_fps=timing["opening"][tag][0]["fps"],
                )
            )
            print(summary[-1], flush=True)
        delta = np.array(
            [
                cards["after"][k]["agreement"] - v["agreement"]
                for k, v in cards["before"].items()
            ]
        )
        print(
            TESTS[test],
            "better",
            (delta > 0).sum(),
            "same score",
            (delta == 0).sum(),
            "worse",
            (delta < 0).sum(),
            flush=True,
        )
    grid.save("summary", summary)


PAPER = "#101923"
TYPE = "#e7edf5"
MUTED = "#bbccdd"
PC = "#d3e0ee"
BEFORE = "#ffbd82"
AFTER = "#77e4c7"


def page(size, title):
    sheet = Image.new("RGB", size, PAPER)
    pen = ImageDraw.Draw(sheet)

    def write(x, y, value, color=TYPE, px=20, anchor="la"):
        pen.text((x, y), value, font=font(px), fill=color, anchor=anchor)

    write(20, 13, title, px=29)
    return sheet, write


def comparison(frames, targets, views, cases, names, filename, full=False):
    """Show the measured LCD pixels at 2× scale and the PC shot without cropping."""
    labels = [
        ("Original PC" if full else "PC   /   4 × 4 average", PC),
        ("Primary   /   Before", BEFORE),
        ("Primary   /   After", AFTER),
        ("Relay   /   Before", BEFORE),
        ("Relay   /   After", AFTER),
    ]
    cols = [(test, tag) for test in TESTS for tag in ROMS]
    refs = {s.name: s.pc for s in cases} if full else targets["pc4"]
    target = "pc" if full else "pc4"
    lookup = {
        (r["test"], r["build"], r["view"]): r for r in views if r["target"] == target
    }
    sheet, write = page((1704, 181 + 273 * len(names)), "Hangar    /    Door rendering")
    write(
        sheet.width - 20,
        19,
        "Matched cameras      ·      RGB555      ·      160 × 112 playfield",
        MUTED,
        21,
        "ra",
    )
    for j, (label, color) in enumerate(labels):
        x = 20 + j * 336
        write(x, 66, label, color, 22)
        ImageDraw.Draw(sheet).rectangle((x, 98, x + 319, 100), fill=color)
        for i, key in enumerate(names):
            y = 111 + 273 * i
            if j == 0:
                arr = refs[key]
                write(x, y, SCENES.get(key, key))
            else:
                test, tag = cols[j - 1]
                arr = frames[test, tag][key]
                info = lookup[test, tag, key]
                write(x, y, f"{info['agreement']:.2f}% close", color)
                write(x + 319, y, f"{info['exact']:.2f}% exact", MUTED, 19, "ra")
            pic = Image.fromarray(arr)
            sheet.paste(pic.resize((320, 224), Image.Resampling.NEAREST), (x, y + 32))
    desc = (
        "Full-width PC frames are scored after a direct 160 × 112 resize."
        if full
        else "Scores use the 4 × 4 averaged PC frames shown at left."
    )
    write(
        20,
        sheet.height - 66,
        desc + "  Close allows two levels per channel. Exact requires zero difference.",
        MUTED,
        19,
    )
    write(
        20,
        sheet.height - 37,
        "Matched backgrounds exclude the gun, actors and HUD. Relay comparisons bypass the primary camera cache in emulator memory.",
        MUTED,
        19,
    )
    sheet.save(OUT / filename)


def animation(timing):
    frames = {tag: np.load(OUT / tag / "opening.npy") for tag in ROMS}
    sheet, write = page((1704, 833), "Hangar    /    Pressing B to lift the door")
    write(1684, 18, "Game Boy Color     ·     Live LCD captures", MUTED, 21, "ra")
    for j, (tag, color) in enumerate(zip(ROMS, (BEFORE, AFTER), strict=True)):
        row = timing["opening"][tag][0]
        ticks = [0] + [int(v) + 1 for v in row["flip_refreshes"].split()]
        y = 72 + j * 356
        write(20, y, tag.title(), color, 23)
        write(
            1684,
            y,
            f"{row['fps']} FPS     /     {row['flips']} page flips in {row['refreshes']} refreshes",
            color,
            21,
            "ra",
        )
        for i, n in enumerate((0, 1, 3, 5, 8)):
            x = 20 + 336 * i
            pic = Image.fromarray(frames[tag][n])
            sheet.paste(pic.resize((320, 288), Image.Resampling.NEAREST), (x, y + 38))
            write(
                x,
                y + 331,
                "Before use" if n == 0 else f"Step {n}    ·    refresh {ticks[n]}",
                MUTED,
                18,
            )
    write(
        20,
        798,
        "Both cache layers enabled. The LCD shows each page on the refresh following the flip. The opening rate includes the initial input delay.",
        MUTED,
        19,
    )
    sheet.save(OUT / "opening.png")


def angles():
    """Show both sides of all four Hangar doors, separate from the PC suite."""
    poses = {
        4: ((2254, 476, 14), (2434, 476, 114)),
        68: ((3630, 1820, 14), (3826, 1820, 114)),
        76: ((3828, 1934, 78), (3828, 2114, 178)),
        81: ((3828, 2542, 78), (3828, 2722, 178)),
    }
    frames, rows = {}, []
    for tag in ROMS:
        c = grid.camera(ROMS[tag].read_bytes())
        try:
            gb, events = c.gb, []
            m = gb.memory
            surface.columns.watch(gb, tag, events.append)
            for sector, sides in poses.items():
                for view, (x, y, yaw) in enumerate(sides):
                    assert c.m.open[y // 16, x // 16]
                    for opened in (False, True):
                        events.clear()
                        c.view(
                            x,
                            y,
                            yaw,
                            grid.VIEW_SHARED,
                            opened=(sector,) if opened else (),
                            hidden=range(c.m.objects),
                        )
                        gb.tick(6, True)
                        m[0xFF40] &= ~2
                        gb.tick(1, True)
                        assert (*position(gb), m[0xC197]) == (x, y, yaw)
                        assert events == ["probe", "grid"] * 2, (sector, x, y, events)
                        frames[tag, sector, view, opened] = gb.screen.ndarray[
                            :112, :, :3
                        ].copy()
                    closed = frames[tag, sector, view, False]
                    delta = difference(closed, frames[tag, sector, view, True])
                    assert delta.any()
                    rows.append(
                        dict(
                            build=tag,
                            sector=sector,
                            x=x,
                            y=y,
                            yaw=yaw,
                            changed_on_open=np.count_nonzero(delta),
                            grid=4,
                        )
                    )
        finally:
            c.gb.stop(save=False)
    grid.save("angles", rows)
    sheet, write = page((1368, 1248), "Hangar    /    Both sides of each door")
    write(1348, 18, "Eight off-axis views    ·    Relay grid", MUTED, 21, "ra")
    for view, side in enumerate(("First side", "Opposite side")):
        for j, (tag, color) in enumerate(zip(ROMS, (BEFORE, AFTER), strict=True)):
            x = 20 + 336 * (view * 2 + j)
            write(x, 65, side + "    /    " + tag.title(), color, 22)
            for i, sector in enumerate(poses):
                y = 106 + 273 * i
                write(x, y, f"Sector {sector}", MUTED, 19)
                pic = Image.fromarray(frames[tag, sector, view, False])
                sheet.paste(
                    pic.resize((320, 224), Image.Resampling.NEAREST), (x, y + 30)
                )
    write(
        20,
        1208,
        "Both cache layers enabled. These emulator views have no matching PC captures and are excluded from the accuracy scores.",
        MUTED,
        19,
    )
    sheet.save(OUT / "angles.png")


def report():
    with patch.multiple(grid, OUT=OUT, ROMS=ROMS), patch.object(surface, "OUT", OUT):
        timing, poses = measured()
        cases = scenes()
        frames, targets, views, accuracy = measure_images(cases, poses)
        summarize(timing, views, accuracy)
        names = (DOOR, OPEN, "entrance")
        comparison(frames, targets, views, cases, names, "doors.png")
        comparison(frames, targets, views, cases, names, "pc-native.png", True)
        comparison(
            frames,
            targets,
            views,
            cases,
            tuple(k for k in SCENES if k not in names),
            "rooms.png",
        )
        animation(timing)
        angles()


def run(task):
    for tag in ROMS:
        if task in ("all", "scores", tag):
            capture(tag)
        if task in ("all", "time", tag):
            time(tag)
    if task in ("all", "report"):
        report()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task", choices=("all", "scores", "time", "report", *ROMS))
    run(cli.parse_args().task)
