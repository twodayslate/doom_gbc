"""Measure the cartridge on moving views, including the ones it didn't cache."""

import struct
import window
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import studio
import verify_motion
from capture90 import LiveHangar, WAD
from command_history import symbols_for
from linker import ENTRY
from moving import camera_key, Decoder
from precompute import BASE, OUT, WIDTHS, save
from replay import camera_history
from score import difference
from timing import path


def covered(scene, rows):
    _, state = camera_key(scene, 85)
    key = scene.pose[:4] + bytes((scene.yaw, scene.zone, scene.eye, state[9]))
    grid = struct.unpack("<hh", scene.pose[4:])
    row = rows.get(key + bytes([window.guard(*grid)]), rows.get(key))
    return (
        row is not None
        and row[0] == state
        and row[2] == struct.unpack("<hh", scene.pose[4:])
    )


def history(groups):
    scenes = camera_history(OUT)
    result = []
    for tag, rows in groups.items():
        hits = sum(covered(scene, rows) for scene in scenes)
        result.append(
            dict(
                cache=tag,
                entries=len(rows),
                draws=len(scenes),
                hits=hits,
                pct=round(100 * hits / len(scenes), 3),
            )
        )
    print(result)
    save("coverage", result)


def run(rows, tag="dense"):
    """Compare the same pose on all builds. Check each wider ROM on its own input too."""
    # The stock BSP call is bypassed on hits. Record at the new dispatch point.
    symbols = symbols_for(BASE).copy()
    symbols["_render_source_bsp"] = ENTRY[0] * 65536 + ENTRY[1]
    with TemporaryDirectory(dir=OUT) as d, patch.object(studio, "D", Path(d)):
        player = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    decoder = Decoder(BASE)
    summary = []
    details = []
    base = verify_motion.Reference(BASE, BASE)
    try:
        for w in WIDTHS:
            for name in verify_motion.ROUTES:
                with patch.object(verify_motion, "symbols_for", return_value=symbols):
                    draws = verify_motion.capture(path(tag + str(w)), name)
                seen = set()
                scores = []
                for scene, raw, _ in draws:
                    k = camera_key(scene, player.sectors)
                    if k in seen:
                        continue
                    seen.add(k)
                    previous = base.read(scene)
                    assert previous[0] == raw[0], (name, w, k[0])
                    hit = covered(scene, rows)
                    if not hit:
                        assert previous == raw, (name, w, k[0])
                    player.projector.prepare([k], stabilize=False)
                    ref = decoder.draw(player.projector.maps[k], 0)
                    pct = [
                        100 * (difference(decoder.decode(r), ref) <= 2).mean()
                        for r in (previous, raw)
                    ]
                    scores.append([hit, *pct])
                    details.append(
                        dict(
                            width=w,
                            route=name,
                            x=k[0][0],
                            y=k[0][1],
                            yaw=scene.yaw,
                            hit=int(hit),
                            before=round(pct[0], 4),
                            after=round(pct[1], 4),
                        )
                    )
                hits, a, b = np.asarray(scores).T
                summary.append(
                    dict(
                        width=w,
                        route=name,
                        views=len(seen),
                        hits=int(hits.sum()),
                        before=round(a.mean(), 4),
                        after=round(b.mean(), 4),
                    )
                )
                print(summary[-1], flush=True)
    finally:
        base.c.gb.stop(save=False)
    save(tag + "-motion-detail", details)
    save(tag + "-motion-accuracy", summary)
