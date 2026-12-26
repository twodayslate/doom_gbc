"""Score 1,734 independent Hangar draws and verify hit/miss parity.

Use the same recorded inputs in fresh emulator states. Compare decoded
background planes, with all three builds' switch cells masked. Only the
reference image uses the desktop projector. This replay is never timed.
"""

from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from capture90 import LiveHangar, WAD
from check_single import OUT, SOURCE, WIDE
import compare_widths
from moving import camera_key
from precompute import BASE, load
from replay import camera_history
from replay_relay import Renderer, planes, save
from replay_wide import covered
from score import difference
from shared import LEVER
import studio

TITLES = {
    "dense160": "Before • live 20",
    "single": "After • single-pass Relay",
    "r20": "Standalone Relay 20",
    "desktop": "Desktop",
}


def summary(rows, hashes):
    for group, subset in [
        ("all", rows),
        ("cache hit", [r for r in rows if r["hit"]]),
        ("cache miss", [r for r in rows if not r["hit"]]),
    ]:
        samples = sum(r["samples"] for r in subset)
        for name, digest in hashes.items():
            yield dict(
                group=group,
                build=name,
                draws=len(subset),
                samples=samples,
                match_pct=round(100 * sum(r[name] for r in subset) / samples, 4),
                exact_pct=round(
                    100 * sum(r[name + "_exact"] for r in subset) / samples, 4
                ),
                pass50=sum(2 * r[name] >= r["samples"] for r in subset),
                better_than_before=sum(r[name] > r["dense160"] for r in subset),
                worse_than_before=sum(r[name] < r["dense160"] for r in subset),
                changed_cells=sum(r[name + "_cells"] for r in subset),
                same_as_single=sum(r[name + "_same"] for r in subset),
                sha256=digest,
            )


def run(path=SOURCE, out=OUT):
    if not __debug__:
        raise RuntimeError("Run the replay with Python assertions enabled")
    paths = {
        "dense160": WIDE / "dense160.gbc",
        "single": path,
        "r20": WIDE.parent / "relay/r20.gbc",
    }
    hashes = {n: sha256(p.read_bytes()).hexdigest() for n, p in paths.items()}
    out.mkdir(exist_ok=True, parents=True)
    scenes = camera_history(out)
    records = load(WIDE / "full")
    with TemporaryDirectory(dir=out) as folder, patch.object(studio, "D", Path(folder)):
        desktop = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    views = [camera_key(s, desktop.sectors) for s in scenes]
    for i in range(0, len(views), 64):
        desktop.projector.prepare(views[i : i + 64], stabilize=False)

    pictures = {n: {} for n in TITLES}
    # The same deterministic sampling rule as the previous Relay replay.
    targets = [int((j + 0.5) * len(scenes) / 8) for j in range(8)]
    labels = []
    rows = []
    with ExitStack() as cleanup:
        # Both cache variants use wide's guarded dispatch. The renderer
        # watches CPU entries for HIT, MISS and each live BSP invocation.
        engines = {
            n: Renderer("r20" if n == "r20" else "dense160", p, cleanup, False)
            for n, p in paths.items()
        }
        for i, (scene, key) in enumerate(zip(scenes, views, strict=True)):
            if i % 250 == 0:
                print("draw", i, flush=True)
            frames = {n: e.draw(scene) for n, e in engines.items()}
            hit = covered(scene, records)
            for name in ("dense160", "single"):
                events = engines[name].calls
                assert events == (["hit"] if hit else ["miss", "bsp"]), (
                    i,
                    name,
                    events,
                    hit,
                )
            before, single = frames["dense160"], frames["single"]
            assert single[0] == before[0] == frames["r20"][0], ("depth or clip", i)
            assert single[3] == before[3], ("lighting", i)
            if hit:
                assert single == before, ("cache payload", i)
            else:
                assert single[3] == frames["r20"][3], ("live lighting", i)

            panel = np.zeros((14, 20), bool)
            for frame in frames.values():
                t, a = planes(frame)
                panel |= (a & 8 != 0) & (np.isin(t, LEVER) | (a & 7 == 4))
            valid = (~panel).repeat(8, 0).repeat(8, 1)
            ref = engines["dense160"].decoder.draw(desktop.projector.maps[key], 0)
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
                single_bsp=engines["single"].calls.count("bsp"),
                samples=int(valid.sum()),
            )
            for name, engine in engines.items():
                row[name + "_same"] = int(frames[name] == single)
                row[name + "_cells"] = int(
                    np.any(planes(frames[name]) != planes(before), axis=0).sum()
                )
                output = engine.decode(frames[name], panel)
                delta = difference(ref, output)
                row[name] = int(np.count_nonzero(valid & (delta <= 2)))
                row[name + "_exact"] = int(np.count_nonzero(valid & (delta == 0)))
                if draw:
                    pictures[name][i] = output
            rows.append(row)

    assert len(rows) == 1734 and not targets
    assert sum(r["hit"] for r in rows) == 20
    assert sum(r["single_bsp"] for r in rows) == 1714
    assert hashes == {n: sha256(p.read_bytes()).hexdigest() for n, p in paths.items()}
    totals = list(summary(rows, hashes))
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
