"""Evaluate the 20-ray surface trials with the existing width protocol.

Use 'scores', 'replay', 'time' and 'controls' independently or omit arguments
for all four. Run 'motion' and 'video' after 'time' and 'controls' respectively.
The primary directory is suppressed only in the forced-camera comparison.
"""

from contextlib import contextmanager
import csv
from statistics import mean
import sys
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw
import compare_columns90 as columns
from compare_fast_views import font
import compare_grid90 as grid
import film_columns90 as film
from score import difference, surfaces, pair, scores
from encode import variants, picture
from native import pixels
from report90 import fmt
import verify_motion
import load91

OUT = columns.OUT.parent / "surfaces"
ROMS = {
    "before": columns.ROMS["w20"],
    **{t: OUT / (t + ".gbc") for t in ("walls", "floors", "both")},
}
LABELS = {
    "before": "Before / 20",
    "walls": "Walls",
    "floors": "Floors",
    "both": "Walls + floors",
}
SLOTS = [(24 + 504 * (i % 2), 108 + 520 * (i // 2)) for i in range(4)]
SIZE = (1032, 1110)


@contextmanager
def experiment():
    # freeplay reserves "before" for the uncached BSP ROM. Every trial
    # here has both caches, so request the dense dispatch hooks on all.
    create = grid.freeplay.create

    def cached(tag, stack):
        with patch.object(grid.freeplay, "path", lambda _: ROMS[tag]):
            return create("dense160", stack)

    with (
        patch.object(grid.freeplay, "create", cached),
        patch.object(columns, "ROMS", ROMS),
        patch.object(columns, "LABELS", LABELS),
        patch.object(columns, "OUT", OUT),
        columns.experiment(),
    ):
        yield


def surface_scores(frames):
    """Keep PC surface masks fixed across all variants. Disjoint, area-weighted."""
    cases = [s for s in grid.shots()[0] if s.background]
    regions = [dict(surfaces(s.labels)) for s in cases]
    reference = np.stack([frames["pc4"][s.name] for s in cases])
    rows = []
    for tag in columns.ROMS:
        actual = np.stack([frames[tag][s.name] for s in cases])
        delta = difference(reference, actual)
        for k in regions[0]:
            mask = np.stack([m[k] for m in regions])
            values = delta[mask]
            if values.size:
                rows.append(
                    dict(
                        build=tag,
                        surface=k,
                        pixels=values.size,
                        match_pct=round(100 * float((values <= 2).mean()), 4),
                        exact_pct=round(100 * float((values == 0).mean()), 4),
                    )
                )
    grid.save("surfaces", rows)


def images(task):
    # The width suite calls the baseline 'grid'. Translate that private
    # name only at the file boundary, never the 'grid' dispatch or count.
    def baseline(items):
        return {
            ("grid" if tag == "before" else tag): value for tag, value in items.items()
        }

    save = grid.save
    sheet = grid.sheet

    def capture(name, frames, labels, titles, scale=2):
        if name == "forced":
            surface_scores(frames)
        sheet(name, frames, labels, titles, scale)

    def record(name, rows):
        if name == "holdout":
            assert len(rows) == 1734
            for row in rows:
                for tag in ROMS:
                    if tag == "before":
                        continue
                    assert (
                        row[tag + "_same_depth_clip_material"]
                        and row[tag + "_same_light"]
                    ), (tag, row["draw"])
                    if row["path"] == "wide":
                        assert row[tag + "_changed_cells"] == 0
                row["before"] = row.pop("grid")
                row["before_exact"] = row.pop("grid_exact")
        else:
            for row in rows:
                if row.get("build") == "grid":
                    row["build"] = "before"
        save(name, rows)

    with (
        patch.object(grid, "save", record),
        patch.object(grid, "sheet", capture),
        patch.object(columns, "ROMS", baseline(ROMS)),
        patch.object(columns, "LABELS", baseline(LABELS)),
        patch.object(grid, "ROMS", baseline(ROMS)),
    ):
        task()


# Bank 1 controls are excluded by the original score. Check that each
# exclusion is a real panel rather than an invalid surface with palette 4.
PANEL = [127, 128, 129, 226, 130, 131, 132, 133, 6, 134]


def detail_ids(bank):
    start = {2: 152, 3: 192}[bank]
    return np.array([start + i + (16 if i >= 4 else 0) for i in range(8)])


def unpack(raw):
    """Four orientations for each live 2bpp pattern, in hardware flip order."""
    return variants(pixels(np.frombuffer(raw, "u1"))).reshape(4, -1, 64)


def replay():
    # Capture WRAM inside the same CPU callback as the map. The rest of a
    # tick may have moved on to the foreground or the opposite page.
    observe = verify_motion.observe
    captures = {}
    rows = []
    primary = {}

    def capture(gb):
        m = gb.memory
        bank = m[0xFF70] & 7
        count = m[0xD5EF]
        assert bank in (2, 3) and bank == m[0xC289] and count <= 8, (
            bank,
            m[0xC289],
            count,
        )
        raw = bytes(m[0xD400 : 0xD400 + 16 * count]) if count else b""
        captures[id(gb)] = bank, count, raw
        return observe(gb)

    class SurfaceRenderer(grid.Renderer):
        def __init__(self, name, path, stack, probe):
            super().__init__(name, path, stack, probe)
            self.tag = next(tag for tag, file in ROMS.items() if file == path)
            self.index = 0
            self.static = self.decoder.tiles.reshape(4, 240, 64)
            if self.tag in ("walls", "both"):
                pos = load91.OFFSET
                raw = path.read_bytes()[pos : pos + load91.SIZE]
                assert (self.decoder.slots[1, 227:] < 0).all()
                self.decoder.slots[1, 227:] = np.arange(240, 269)
                self.static = np.concatenate([self.static, unpack(raw)], axis=1)

        def decode(self, frame, panel):
            bank, count, raw = captures.pop(id(self.engine.c.gb))
            width = self.static.shape[1]
            slots = self.decoder.slots.copy()
            tiles = self.static
            if count:
                ids = detail_ids(bank)[:count]
                assert (slots[1, ids] < 0).all()
                slots[1, ids] = np.arange(width, width + count)
                tiles = np.concatenate([tiles, unpack(raw)], axis=1)
            tile, attr = grid.planes(frame)
            vb = (attr & 8) >> 3
            pal = attr & 7
            idx = slots[vb, tile]
            controls = (vb == 1) & (
                ((pal == 4) & np.isin(tile, PANEL))
                | (np.isin(tile, grid.LEVER) & np.isin(pal, [0, 1, 2, 4]))
            )
            assert np.all(~controls | panel)
            valid = ((idx >= 0) & ~np.isin(pal, [4, 7])) | controls
            valid &= (attr & 0x90) == 0
            if not valid.all():
                y, x = np.argwhere(~valid)[0]
                raise AssertionError(
                    (self.tag, self.index, bank, count, y, x, tile[y, x], attr[y, x])
                )
            idx[controls] = 0
            ink = tiles[(attr & 96) >> 5, idx]
            # Ink 3 on palette 3 is a live HUD color, not wall paint.
            assert not (ink[pal == 3] == 3).any(), (self.tag, self.index, "HUD color")
            ramps = self.decoder.pal.copy()
            ramps[5] = self.decoder.light[frame[3]]
            result = picture(ramps[pal[:, :, None], ink])[0]
            hit = self.calls == ["hit"]
            if hit:
                assert not count and idx.max() < 240
                if self.tag == "before":
                    primary[self.index] = result
                else:
                    np.testing.assert_array_equal(result, primary[self.index])
            rows.append(
                dict(
                    draw=self.index,
                    build=self.tag,
                    buffer=bank,
                    slots=count,
                    slots_used=np.unique(idx[idx >= width]).size,
                    detail_cells=int((idx >= width).sum()),
                    extra_cells=int(((idx >= 240) & (idx < width)).sum()),
                    controls=int(controls.sum()),
                )
            )
            self.index += 1
            return result

    with (
        patch.object(grid, "Renderer", SurfaceRenderer),
        patch.object(verify_motion, "observe", capture),
    ):
        images(columns.replay)
    assert len(rows) == 1734 * len(ROMS) and len(primary) == 20 and not captures
    grid.save("slots", rows)


def layout(title, keys, streams):
    frame = Image.new("RGB", SIZE, "#0c1219")
    d = ImageDraw.Draw(frame)
    d.text((24, 12), title, font=font(28), fill="#f4f6ff")
    d.text(
        (1008, 16), " + ".join(keys).upper(), font=font(23), fill="#bbcee0", anchor="ra"
    )
    for label, (x, y), color, (fps, counts, _) in zip(
        LABELS.values(), SLOTS, film.COLORS[:4], streams, strict=True
    ):
        d.text((x, y - 44), label, font=font(24), fill=color)
        d.text(
            (x + 480, y - 44), f"{fps:.2f} FPS", font=font(24), fill=color, anchor="ra"
        )
        d.rectangle((x, y - 12, x + 479, y - 10), fill=color)
        d.text(
            (x, y + 439),
            f"{counts['wide']} exact     /     {counts['grid']} grid     /     {counts['live']} live",
            font=font(20),
            fill="#bbcee0",
        )
    return frame


def movies(task):
    with (
        patch.object(film, "layout", layout),
        patch.object(film, "SLOTS", SLOTS),
        patch.object(film, "SIZE", SIZE),
    ):
        film.run([task])


def read(name):
    with (OUT / (name + ".csv")).open(newline="") as fp:
        return list(csv.DictReader(fp))


def summary():
    manifest = grid.signature()
    for name in ("time", "controls", "scores", "replay"):
        assert manifest == [
            dict(r, size=int(r["size"])) for r in read("builds-" + name)
        ], name
    grid.save("builds", manifest)
    rows = []
    for tag in ROMS:

        def get(name, **fields):
            (match,) = [
                r
                for r in read(name)
                if r["build"] == tag and fields.items() <= r.items()
            ]
            return match

        speed = {
            r["route"]: float(r["fps"]) for r in read("timing") if r["build"] == tag
        }
        assert len(speed) == 12
        forced = get("accuracy", test="forced", target="pc4")
        replay = get("holdout-summary", group="all")
        assert replay["live"] == "0" and replay["draws"] == "1734"
        routes = (
            "offset",
            "curved",
            "reverse",
            "combat-offset",
            "walkway-offset",
            "climb-offset",
        )
        rows.append(
            dict(
                build=tag,
                coverage_pct=replay["hit_pct"],
                continuous_fps=get("continuous")["fps"],
                six_route_mean_fps=round(mean(speed[k] for k in routes), 5),
                combat_fps=speed["combat-offset"],
                walkway_fps=speed["walkway-offset"],
                stairs_fps=speed["climb-offset"],
                pc4_grid_pct=forced["agreement"],
                pc4_grid_exact_pct=forced["exact"],
                pc4_primary_pct=get("accuracy", test="cached", target="pc4")[
                    "agreement"
                ],
                desktop_replay_pct=replay["match_pct"],
                wall_pct=get("surfaces", surface="wall")["match_pct"],
                floor_pct=get("surfaces", surface="floor")["match_pct"],
                boundary_pct=forced["boundary"],
            )
        )
        print(rows[-1], flush=True)
    grid.save("summary", rows)
    sheet({row["build"]: row for row in rows})


def sheet(stats):
    # Re-capture the original buffers instead of extracting parts of a sheet.
    examples = [s for s in grid.shots()[0] if s.background][:7]
    names = {
        "entrance": "Entrance",
        "stairs-bottom": "Stairs",
        "toxic-walkway": "Walkway",
        "door-open": "Open door",
        "computer": "Computer room",
    }
    cases = [s for s in examples if s.name in names]
    assert len(cases) == 5
    cols = ["pc", *ROMS]
    titles = ["PC  /  4 × 4", *LABELS.values()]
    colors = ["#9dcaff", "#93ebc9", "#dfc399", "#c2b8ff", "#feb6bf"]
    ref = {
        s.name: pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases
    }
    frames = {"pc": ref}
    for tag in ROMS:
        frames[tag], _, _ = grid.capture(tag, cases, "forced")
    views = {
        (r["build"], r["view"]): r["agreement"]
        for r in read("views")
        if r["test"] == "forced" and r["target"] == "pc4"
    }
    compact(cases, frames, views, names)
    page = Image.new("RGB", (1712, 1660), "#0d141c")
    d = ImageDraw.Draw(page)

    def label(x, y, t, size, color="#e9f0fa", anchor="la"):
        d.text((x, y), t, font=font(size), fill=color, anchor=anchor)

    label(24, 16, "Hangar    /    Surface tiles", 34)
    label(
        1688,
        24,
        "Five matched cameras     •     160 × 112 backgrounds",
        22,
        "#a4bacc",
        "ra",
    )
    for j, (tag, title, color) in enumerate(zip(cols, titles, colors, strict=True)):
        x = 24 + 336 * j
        label(x, 81, title, 25, color)
        d.rectangle((x, 121, x + 319, 123), fill=color)
        if j == 0:
            label(x, 137, "Six-route mean FPS", 20)
            label(x, 172, "123-view PC match", 20)
        else:
            for y, k, unit in [
                (137, "six_route_mean_fps", ""),
                (172, "pc4_grid_pct", "%"),
            ]:
                val = fmt(str(stats[tag][k])) + unit
                label(x, y, val, 22)
        for i, s in enumerate(cases):
            y = 229 + 279 * i
            if j == 0:
                label(x, y, names[s.name], 20, color)
            else:
                value = scores(ref[s.name], frames[tag][s.name])["match_pct"]
                assert abs(float(views[tag, s.name]) - value) < 0.0001
                label(x, y, fmt(views[tag, s.name]) + "%", 20, color)
            page.paste(
                Image.fromarray(frames[tag][s.name]).resize(
                    (320, 224), Image.Resampling.NEAREST
                ),
                (x, y + 31),
            )
    label(
        24,
        1621,
        "Exact-view cache bypassed for pixel tests only.   Match allows ±2 per RGB555 channel.   FPS measured separately in gameplay.",
        19,
        "#b7c8db",
    )
    page.save(OUT / "comparison.png")


def compact(cases, frames, views, names):
    """Generate a smaller three-way comparison directly from matched frames."""
    page = Image.new("RGB", (1024, 1520), "#0d141c")
    d = ImageDraw.Draw(page)
    d.text((20, 14), "Hangar   /   Shared Tiles", font=font(32), fill="#e9f0fa")
    d.text(
        (1004, 23),
        "Matched grid views   •   160 × 112",
        anchor="ra",
        font=font(21),
        fill="#adbfce",
    )
    for j, (tag, title, color) in enumerate(
        [
            ("pc", "PC   /   4 × 4", "#93bdfb"),
            ("before", "Before", "#f7c593"),
            ("both", "After", "#85e1be"),
        ]
    ):
        x = 20 + 332 * j
        d.text((x, 68), title, font=font(25), fill=color)
        d.rectangle((x, 105, x + 319, 107), fill=color)
        for i, s in enumerate(cases):
            y = 117 + i * 272
            value = names[s.name] if tag == "pc" else fmt(views[tag, s.name]) + "%"
            d.text((x, y), value, font=font(20), fill=color)
            page.paste(
                Image.fromarray(frames[tag][s.name]).resize(
                    (320, 224), Image.Resampling.NEAREST
                ),
                (x, y + 30),
            )
    d.text(
        (20, 1480),
        "PC pixel match within two RGB555 steps per channel. Exact-view cache bypassed for this test.",
        font=font(18),
        fill="#adbfce",
    )
    page.save(OUT / "pc-before-after.png")


def run(args):
    tasks = {
        "controls": grid.boot,
        "time": grid.time,
        "scores": lambda: images(columns.compare),
        "replay": replay,
    }
    with experiment():
        start = grid.signature()
        for name in args or [*tasks, "summary"]:
            if name in ("motion", "video"):
                movies("motion" if name == "motion" else "controls")
            elif name == "summary":
                summary()
            else:
                tasks[name]()
                assert start == grid.signature()
                grid.save("builds-" + name, start)


if __name__ == "__main__":
    run(sys.argv[1:])
