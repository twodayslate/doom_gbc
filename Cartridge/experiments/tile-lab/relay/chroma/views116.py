"""Measure changes to LCD colors independently of CPU-only pixel parity."""

from unittest.mock import patch

import numpy as np

from build116 import BEFORE, OUT
import bench91 as surface
import bench92 as edges
import bench93 as posts
import compare_columns90 as columns
import compare_grid90 as grid
from encode import picture
import load91
import matched
from score import pair, scores

ROMS = {"before": BEFORE, "after": OUT / "both.gbc"}
SCENES = {
    "computer": "Computer room",
    "door-closed": "Closed door",
    "door-open": "Open door",
    "stairs-bottom": "Stairwell",
    "stairs-top": "Upper landing",
    "toxic-walkway": "Green walkway",
    "portals-014": "Outdoor ledge",
    "entrance": "Entrance",
}


def compare():
    """Use the v90 camera protocol. Appearance is intentionally different."""
    cases = [s for s in grid.shots()[0] if s.background]
    rotated = list(grid.shift(cases))
    assert (len(cases), len(rotated)) == (123, 120)
    columns.offsets(cases)
    dummy = np.zeros((112, 160, 3), "u1")
    pc = {
        tag: {s.name: pair(s.pc, dummy, mode)[0] for s in cases}
        for tag, mode in [("pc4", "pc-4x4"), ("pc", "native")]
    }
    summary, details = [], []
    for name, group in [("cached", cases), ("forced", cases), ("rotated", rotated)]:
        if name != "forced":
            desktop, poses = matched.capture(grid.BASE, group, desktop=True)
        refs = {"desktop": desktop}
        if name != "rotated":
            refs.update(pc)
        frames, actors = refs.copy(), {}
        for tag in columns.ROMS:
            actual, p, paths = grid.capture(tag, group, name)
            assert p == poses
            frames[tag] = actual
            actors[tag], ap, _ = grid.capture(tag, group[:7], name, actors=True)
            assert all(poses[k] == v for k, v in ap.items())
            for target, ref in refs.items():
                stats = matched.scores(group, ref, actual, tag)
                if name == "rotated":
                    stats["boundary"] = ""
                summary.append(
                    dict(
                        test=name, target=target, **grid.total(paths.values()), **stats
                    )
                )
                for case in group:
                    key = case.name
                    m = scores(ref[key], actual[key])
                    x, y, yaw = poses[key][:3]
                    details.append(
                        dict(
                            test=name,
                            build=tag,
                            target=target,
                            view=key,
                            x=x,
                            y=y,
                            yaw=yaw,
                            **paths[key],
                            agreement=round(m["match_pct"], 4),
                            exact=round(m["exact555_pct"], 4),
                        )
                    )
        names = [k for k in grid.labels(cases) if k[0] in actors["grid"]]
        grid.sheet(name + "-actors", actors, names, columns.LABELS)
        titles = {**columns.LABELS, "desktop": "Desktop"}
        if name != "rotated":
            titles["pc4"] = "PC   /   4 × 4"
        grid.sheet(name, frames, names, titles)
    grid.save("accuracy", summary)
    grid.save("views", details)


def fixed():
    rows = []
    original = grid.sheet

    def capture(name, frames, *args, **kwargs):
        if name in ("cached", "forced", "rotated") or name.endswith("-actors"):
            rows.extend(posts.parity(name, frames))
            if name.endswith("-actors"):
                for key, a in frames["grid"].items():
                    b = frames["after"][key]
                    # The status frame also uses palette 2. Require the exact
                    # three gray substitutions in the exposed HUD chrome.
                    src, dst = a[112:], b[112:]
                    changed = (src != dst).any(-1)
                    allowed = np.zeros_like(changed)
                    for old, new, n in [(6, 4, 1166), (16, 14, 427), (25, 24, 321)]:
                        used = (src == old * 8).all(-1) & (dst == new * 8).all(-1)
                        assert used.sum() == n, (name, key, old, used.sum())
                        allowed |= used
                    np.testing.assert_array_equal(changed, allowed)
        original(name, frames, *args, **kwargs)

    with patch.object(grid, "sheet", capture):
        surface.images(compare)
    assert len(rows) == 394
    grid.save("art-changes", rows)


def replay():
    """Use the two resident tile banks and each ROM's actual lighting."""

    class Renderer(grid.Renderer):
        def __init__(self, name, path, stack, probe):
            super().__init__(name, path, stack, probe)
            extra = path.read_bytes()[load91.OFFSET : load91.OFFSET + load91.SIZE]
            self.inks = np.concatenate(
                [self.decoder.tiles.reshape(4, 240, 64), surface.unpack(extra)], axis=1
            )
            self.slots = self.decoder.slots.copy()
            assert (self.slots[1, 227:] < 0).all()
            self.slots[1, 227:] = np.arange(240, 269)

        def decode(self, frame, panel):
            tile, attr = grid.planes(frame)
            pal = attr & 7
            vb = (attr & 8) >> 3
            idx = self.slots[vb, tile]
            controls = (vb == 1) & (
                ((pal == 4) & np.isin(tile, surface.PANEL))
                | (np.isin(tile, grid.LEVER) & np.isin(pal, [0, 1, 2, 4]))
            )
            assert np.all(~controls | panel)
            assert not np.any(attr & 0x90)
            assert np.all(controls | ((idx >= 0) & ~np.isin(pal, [4, 7])))
            idx[controls] = 0
            if self.calls == ["hit"]:
                assert idx.max() < 240
            ink = self.inks[(attr & 96) >> 5, idx]
            assert not np.any(ink[pal == 3] == 3)
            colors = self.decoder.pal.copy()
            colors[5] = self.decoder.light[frame[3]]
            return picture(colors[pal[:, :, None], ink])[0]

    # columns.replay verifies exact primary tile maps. The v91 wrapper
    # also checks depth, clipping, light index and material for every pose.
    with patch.object(grid, "Renderer", Renderer):
        surface.images(columns.replay)


def chart(path, tags, stats, frames, views):
    if path != "pc-before-after.png":
        return
    with patch.dict(edges.COLORS, after="#7cddbc"):
        render(
            path,
            ["pc", "before", "after"],
            stats,
            frames,
            views,
            heading="Hangar   /   Lighting and materials",
        )


render = edges.chart


def run(task):
    with (
        patch.multiple(surface, ROMS=ROMS, LABELS=posts.LABELS, OUT=OUT),
        patch.multiple(
            edges, ROMS=ROMS, LABELS=posts.LABELS, OUT=OUT, NAMES=SCENES, chart=chart
        ),
        surface.experiment(),
    ):
        if task == "summary":
            with patch.object(surface, "sheet", edges.sheet):
                surface.summary()
        else:
            manifest = grid.signature()
            {"scores": fixed, "replay": replay}[task]()
            assert grid.signature() == manifest
            grid.save("builds-" + task, manifest)
