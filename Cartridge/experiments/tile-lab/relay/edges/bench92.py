"""Measure secondary-cache geometry with the resident 269-pattern atlas.

The timing, input, matched camera and holdout protocols come from bench91.
Run time, controls, scores and replay in any order, then summary. The optional
motion and video tasks record the timing and controls paths respectively.
"""

from contextlib import contextmanager
import sys
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import bench91 as surface
import compare_columns90 as columns
import compare_grid90 as grid
from compare_fast_views import font
from encode import picture
import load91
from report90 import fmt
from score import pair, scores
import verify_motion

OUT = surface.OUT.parent / "edges"
BEFORE = surface.ROMS["both"]
LABELS = {
    "before": "Before",
    "risers": "Risers",
    "contours": "Contours",
    "both": "Risers + contours",
}


def cartridges(folder):
    return {t: BEFORE if t == "before" else folder / f"{t}.gbc" for t in LABELS}


ROMS = cartridges(OUT)


@contextmanager
def settings():
    with (
        patch.object(surface, "ROMS", ROMS),
        patch.object(surface, "LABELS", LABELS),
        patch.object(surface, "OUT", OUT),
    ):
        yield


@contextmanager
def experiment():
    with settings(), surface.experiment():
        yield


def replay():
    """Decode secondary maps from their resident tiles with live palette 5."""
    rows = []
    buffers = {}
    primary = {}
    observe = verify_motion.observe

    def capture(gb):
        m = gb.memory
        bank = m[0xFF70] & 7
        assert bank in (2, 3) and bank == m[0xC289]
        assert not m[0xD5EF], "Unexpected dynamic tile reservation"
        buffers[id(gb)] = bank
        return observe(gb)

    class Renderer(grid.Renderer):
        def __init__(self, name, path, stack, probe):
            super().__init__(name, path, stack, probe)
            self.tag = next(tag for tag, file in ROMS.items() if file == path)
            self.index = 0
            rom = path.read_bytes()
            assert (
                rom[load91.CALLER : load91.CALLER + len(load91.ENTRY)] == load91.ENTRY
            )
            extra = rom[load91.OFFSET : load91.OFFSET + load91.SIZE]
            self.tiles = np.concatenate(
                [self.decoder.tiles.reshape(4, 240, 64), surface.unpack(extra)], axis=1
            )
            self.slots = self.decoder.slots.copy()
            assert (self.slots[1, 227:] < 0).all()
            self.slots[1, 227:] = np.arange(240, 269)

        def decode(self, frame, panel):
            bank = buffers.pop(id(self.engine.c.gb))
            tile, attr = grid.planes(frame)
            vb, pal = (attr & 8) >> 3, attr & 7
            idx = self.slots[vb, tile]
            controls = (vb == 1) & (
                ((pal == 4) & np.isin(tile, surface.PANEL))
                | (np.isin(tile, grid.LEVER) & np.isin(pal, [0, 1, 2, 4]))
            )
            assert np.all(~controls | panel)
            valid = ((idx >= 0) & ~np.isin(pal, [4, 7])) | controls
            valid &= (attr & 0x90) == 0
            if not valid.all():
                y, x = np.argwhere(~valid)[0]
                raise AssertionError(
                    (self.tag, self.index, bank, y, x, tile[y, x], attr[y, x])
                )
            idx[controls] = 0
            ink = self.tiles[(attr & 96) >> 5, idx]
            assert not (ink[pal == 3] == 3).any(), (self.tag, self.index, "HUD color")
            ramps = self.decoder.pal.copy()
            ramps[5] = self.decoder.light[frame[3]]
            result = picture(ramps[pal[:, :, None], ink])[0]
            if self.calls == ["hit"]:
                assert idx.max() < 240
                if self.tag == "before":
                    primary[self.index] = result
                else:
                    np.testing.assert_array_equal(result, primary[self.index])
            rows.append(
                dict(
                    draw=self.index,
                    build=self.tag,
                    buffer=bank,
                    extra_cells=int((idx >= 240).sum()),
                    controls=int(controls.sum()),
                )
            )
            self.index += 1
            return result

    with (
        patch.object(grid, "Renderer", Renderer),
        patch.object(verify_motion, "observe", capture),
    ):
        surface.images(columns.replay)
    assert len(rows) == 1734 * len(ROMS) and len(primary) == 20 and not buffers
    grid.save("slots", rows)


NAMES = {
    "stairs-bottom": "Stairwell",
    "stairs-top": "Upper landing",
    "portals-008": "Raised platform",
    "edges-011": "Stair sidewall",
    "toxic-walkway": "Green walkway",
    "door-open": "Open doorway",
    "computer": "Computer room",
}
COLORS = {
    "pc": "#9bc5ee",
    "before": "#f3bb87",
    "risers": "#b4b2ef",
    "contours": "#edacdc",
    "both": "#7cddbc",
}


def chart(path, tags, stats, frames, views, *, heading="Hangar   /   Steps and edges"):
    """Scale only by integer multiples from unaltered 160 × 112 backgrounds."""
    width = 336 * len(tags) + 24
    height = 268 + len(NAMES) * 274 + 70
    page = Image.new("RGB", (width, height), "#101720")
    d = ImageDraw.Draw(page)

    def text(x, y, title, size, ink="#e7effa", anchor="la"):
        d.text((x, y), title, font=font(size), fill=ink, anchor=anchor)

    text(28, 16, heading, 32)
    text(width - 28, 25, "123 grid views     •     160 × 112", 21, "#afc3d5", "ra")
    labels = {"pc": "PC   /   4 × 4", **LABELS}
    if len(tags) == 3:
        labels["both"] = "After"
    metrics = [
        ("PC pixel match", "pc4_grid_pct", "%"),
        ("Lower walls", "lower_wall_pct", "%"),
        ("Boundaries", "boundary_pct", "%"),
        ("Six-route mean FPS", "six_route_mean_fps", ""),
    ]
    for j, tag in enumerate(tags):
        x = 28 + j * 336
        color = COLORS[tag]
        text(x, 74, labels[tag], 24, color)
        d.rectangle((x, 111, x + 319, 113), fill=color)
        for k, (label, key, unit) in enumerate(metrics):
            y = 124 + k * 31
            if tag == "pc":
                text(x, y, label, 19, "#b4c4d7")
            else:
                text(x, y, fmt(str(stats[tag][key])) + unit, 20)
        for i, (key, name) in enumerate(NAMES.items()):
            y = 268 + 274 * i
            title = name if tag == "pc" else fmt(views[tag, key]) + "%"
            text(x, y, title, 20, color)
            page.paste(
                Image.fromarray(frames[tag][key]).resize(
                    (320, 224), Image.Resampling.NEAREST
                ),
                (x, y + 30),
            )
    text(
        28,
        height - 67,
        "The PC test bypasses the primary cache. Match allows two RGB555 steps per channel.",
        18,
        "#b4c4d7",
    )
    text(
        28,
        height - 40,
        "Gameplay FPS counts completed page flips with both cache layers enabled.",
        18,
        "#b4c4d7",
    )
    page.save(OUT / path)


def sheet(stats):
    """Extend the v91 table and verify the paired captures against raw scores."""
    lower = {
        r["build"]: r["match_pct"]
        for r in surface.read("surfaces")
        if r["surface"] == "lower wall"
    }
    for tag, row in stats.items():
        row["lower_wall_pct"] = lower[tag]
    grid.save("summary", list(stats.values()))
    cases = [s for s in grid.shots()[0] if s.background and s.name in NAMES]
    assert len(cases) == len(NAMES)
    dummy = np.zeros((112, 160, 3), "u1")
    frames = {"pc": {s.name: pair(s.pc, dummy, "pc-4x4")[0] for s in cases}}
    views = {
        (row["build"], row["view"]): row["agreement"]
        for row in surface.read("views")
        if row["test"] == "forced" and row["target"] == "pc4"
    }
    for tag in ROMS:
        frames[tag], _, _ = grid.capture(tag, cases, "forced")
        for key in NAMES:
            score = scores(frames["pc"][key], frames[tag][key])["match_pct"]
            assert abs(float(views[tag, key]) - score) < 0.0001, (tag, key)
    chart("pc-before-after.png", ["pc", "before", "both"], stats, frames, views)
    chart("comparison.png", ["pc", *ROMS], stats, frames, views)


def run(args):
    with (
        settings(),
        patch.object(surface, "replay", replay),
        patch.object(surface, "sheet", sheet),
    ):
        surface.run(args)


if __name__ == "__main__":
    run(sys.argv[1:])
