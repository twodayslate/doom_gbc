"""Compare four native backgrounds on every draw from the independent Hangar replay.

Replay each recorded input state on a separate cold copy of each ROM. Use the
desktop projector only for the reference column. This is a visual regression
test. Timings must come from uninterrupted gameplay in a different run.
"""

from contextlib import ExitStack
import csv
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from capture90 import LiveHangar, WAD
from command_history import symbols_for
import compare_widths
from holdout import forty
import linker
import moving
from moving import camera_key
from precompute import BASE, OUT as WIDE
from replay import camera_history
from score import difference
from shared import LEVER
import studio
import verify_motion

OUT = WIDE.parent / "relay"
TITLES = {
    "before": "Live 20",
    "dense160": "Cached 160",
    "r20": "Relay 20",
    "r40": "Relay 40",
    "desktop": "Desktop",
}
BEARINGS = bytes(
    round(math.atan((4 * i + 2 - 80) / 80) * 256 / math.tau) & 255 for i in range(40)
)


def save(path, rows):
    with path.open("w", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class Renderer:
    """Track the dispatch, all live ray passes, and which cached views resolve."""

    def __init__(self, name, path, cleanup, probe):
        self.name = name
        symbols = symbols_for(BASE).copy()
        # The postlinked builds retain the atlas, light symbols, and dispatch
        # addresses. Decode each ROM's actual data, including changed tiles.
        with patch.object(moving, "symbols_for", return_value=symbols):
            self.decoder = moving.Decoder(path)
        # Perform the cold-start assertions before the cache and both BSP
        # passes, so the second half can see the first pass's scratch data.
        symbols["_render_source_bsp"] = 0xEA7B54
        with patch.object(verify_motion, "symbols_for", return_value=symbols):
            self.engine = verify_motion.Reference(path, BASE)
        gb = self.engine.c.gb
        cleanup.callback(gb.stop, save=False)
        self.calls = []
        self.angles = []
        self.strips = []
        self.probe = probe and name in ("r20", "r40")
        if self.probe:
            # Only the last 20-column block of the normal tile writer
            # dispatches here. Record the native planes before and after
            # each new strip pass, before blending the two halves on 40.
            def capture(label):
                m = gb.memory
                planes = np.array([m[a : a + 448] for a in (0xD000, 0xD200)], "u1")
                self.strips.append((label, planes.reshape(2, 14, 32)[:, :, :20]))

            gb.hook_register(249, 0x42C3, capture, "in")
            gb.hook_register(249, 0x42D0, capture, "out")

        if name == "dense160":
            gb.hook_register(*linker.HIT, self.calls.append, "hit")
            gb.hook_register(*linker.MISS, self.calls.append, "miss")

        def bsp(_):
            self.calls.append("bsp")
            if name == "r40":
                self.angles.append(bytes(gb.memory[0xD42B:0xD43F]))

        gb.hook_register(*linker.BSP, bsp, None)

    def draw(self, state):
        self.calls.clear()
        self.angles.clear()
        self.strips.clear()
        if self.name == "r40":
            # The ordinary depth snapshot assumes exactly duplicated depths.
            with patch.object(verify_motion, "observe", forty):
                frame = self.engine.read(state)
            assert self.calls == ["bsp", "bsp"]
            assert self.angles == [BEARINGS[::2], BEARINGS[1::2]]
        else:
            frame = self.engine.read(state)
            if self.name == "dense160":
                assert self.calls in (["hit"], ["miss", "bsp"])
            else:
                assert self.calls == ["bsp"]
        if self.probe:
            assert [label for label, _ in self.strips] == [
                "in",
                "out",
            ] * self.calls.count("bsp"), (
                self.name,
                self.calls,
                [k for k, _ in self.strips],
            )
        return frame

    def changes(self):
        # Each live column counts once if the pass changed at least one
        # tile ID or attribute. A repeated write of the same pair is free
        # of visual effect and does not count as a change.
        return sum(
            int(np.any(a != b, axis=(0, 1)).sum())
            for (_, a), (_, b) in zip(self.strips[::2], self.strips[1::2], strict=True)
        )

    def decode(self, frame, panel):
        p = planes(frame).copy()
        # Mark ignored switch cells with a valid slot for the decoder.
        p[:, panel] = np.array([[2], [0]])
        return self.decoder.draw(p, frame[3])


def planes(raw):
    return np.frombuffer(raw[1] + raw[2], "u1").reshape(2, 14, 20)


def summarize(rows, names):
    for group, values in [
        ("all", rows),
        ("cache hit", [r for r in rows if r["hit"]]),
        ("cache miss", [r for r in rows if not r["hit"]]),
    ]:
        samples = sum(r["samples"] for r in values)
        for name in names:
            yield dict(
                group=group,
                build=name,
                draws=len(values),
                samples=samples,
                match_pct=round(100 * sum(r[name] for r in values) / samples, 4),
                exact_pct=round(
                    100 * sum(r[name + "_exact"] for r in values) / samples, 4
                ),
                strip_changes=sum(r[name + "_changes"] for r in values)
                if name + "_changes" in values[0]
                else "",
                strip_columns=len(values) * int(name[1:])
                if name + "_changes" in values[0]
                else "",
                pass50=sum(2 * r[name] >= r["samples"] for r in values),
                better_than_stock=sum(r[name] > r["before"] for r in values),
                worse_than_stock=sum(r[name] < r["before"] for r in values),
            )


def run(out=OUT, live20=OUT / "r20.gbc", live40=OUT / "r40.gbc", probe=True):
    paths = {
        "before": BASE,
        "dense160": WIDE / "dense160.gbc",
        "r20": live20,
        "r40": live40,
    }
    for path in paths.values():
        assert path.stat().st_size == 8 * 1024**2
    out.mkdir(exist_ok=True, parents=True)
    scenes = camera_history(out)
    with TemporaryDirectory(dir=out) as folder, patch.object(studio, "D", Path(folder)):
        player = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    views = [camera_key(s, player.sectors) for s in scenes]
    for i in range(0, len(views), 64):
        player.projector.prepare(views[i : i + 64], stabilize=False)
    rows = []
    pictures = {tag: {} for tag in TITLES}
    # Choose the midpoint of each eighth of the replay, advancing past a
    # native switch or a cache hit. Selection does not inspect the score.
    targets = [int((j + 0.5) * len(scenes) / 8) for j in range(8)]
    labels = []
    with ExitStack() as cleanup:
        engines = {n: Renderer(n, p, cleanup, probe) for n, p in paths.items()}
        for i, (scene, key) in enumerate(zip(scenes, views, strict=True)):
            if i % 250 == 0:
                print("draw", i, flush=True)
            frames = {n: e.draw(scene) for n, e in engines.items()}
            hit = engines["dense160"].calls == ["hit"]
            assert frames["r20"][0] == frames["before"][0], ("depth or clips", i)
            if not hit:
                assert frames["before"] == frames["dense160"], ("cache miss", i)
            # The desktop player preserves live switch panels. Exclude the
            # union of those native cells from every score in this frame.
            panel = np.zeros((14, 20), bool)
            for frame in frames.values():
                t, a = planes(frame)
                panel |= (a & 8 != 0) & (np.isin(t, LEVER) | (a & 7 == 4))
            valid = (~panel).repeat(8, 0).repeat(8, 1)
            ref = engines["before"].decoder.draw(player.projector.maps[key], 0)
            draw = targets and i >= targets[0] and not hit and not panel.any()
            if draw:
                targets.pop(0)
                labels.append((i, f"Draw {i}    /    cache miss"))
                pictures["desktop"][i] = ref
            x, y, yaw, sector, eye = key[0]
            row = dict(
                draw=i,
                x=x,
                y=y,
                yaw=yaw,
                sector=sector,
                eye=eye,
                hit=int(hit),
                samples=int(valid.sum()),
            )
            for name, e in engines.items():
                if e.probe:
                    row[name + "_changes"] = e.changes()
                output = e.decode(frames[name], panel)
                delta = difference(ref, output)
                row[name] = int(np.count_nonzero(valid & (delta <= 2)))
                row[name + "_exact"] = int(np.count_nonzero(valid & (delta == 0)))
                if draw:
                    pictures[name][i] = output
            rows.append(row)
    assert not targets
    totals = list(summarize(rows, paths))
    save(out / "holdout.csv", rows)
    save(out / "holdout-summary.csv", totals)
    with (
        patch.object(compare_widths, "OUT", out),
        patch.dict(compare_widths.LABELS, TITLES),
    ):
        compare_widths.sheet(pictures, list(TITLES), labels, "holdout")
    for row in totals:
        print(row)


if __name__ == "__main__":
    run()
