"""Run every historical camera through the ROMs and verify which path was taken."""

from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np

import linker
import studio
import verify_motion
from command_history import symbols_for
from capture90 import LiveHangar, WAD
from moving import Decoder, camera_key
from precompute import BASE, OUT, load, save
from replay import camera_history
from replay_wide import covered
from score import difference
from shared import LEVER
from timing import path
from verify_motion import Reference


def forty(gb):
    # The native depth snapshot only accepts paired depths. Live 40 writes
    # all forty individually. Read the two planes without changing those lanes.
    m = gb.memory

    def plane(addr):
        return b"".join(bytes(m[i : i + 20]) for i in range(addr, addr + 14 * 32, 32))

    return bytes(m[0xC1B8:0xC208]), plane(0xD000), plane(0xD200), m[0xD218]


def run():
    scenes = camera_history(OUT)
    records = load(OUT / "full")
    with TemporaryDirectory(dir=OUT) as folder, patch.object(studio, "D", Path(folder)):
        player = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    dec = Decoder(BASE)
    pred = [camera_key(s, player.sectors) for s in scenes]
    for i in range(0, len(pred), 64):
        player.projector.prepare(pred[i : i + 64], stabilize=False)
    rows = []
    tests = {"before": None, "dense160": 1, "hybrid": 2}
    symbols = symbols_for(BASE).copy()
    symbols["_render_source_bsp"] = linker.ENTRY[0] * 65536 + linker.ENTRY[1]
    with ExitStack() as cleanup:
        engines = {"before": Reference(BASE, BASE)}
        events = {}
        for name in tests:
            if name != "before":
                with patch.object(verify_motion, "symbols_for", return_value=symbols):
                    engines[name] = Reference(path(name), BASE)
            g = engines[name].c.gb
            cleanup.callback(g.stop, save=False)
            if name != "before":
                events[name] = []
                for loc, tag in [
                    (linker.HIT, "hit"),
                    (linker.MISS, "miss"),
                    (linker.BSP, "bsp"),
                ]:
                    g.hook_register(*loc, events[name].append, tag)
        for i, scene in enumerate(scenes):
            hit = covered(scene, records)
            if i % 250 == 0:
                print("draw", i, flush=True)
            maps = {}
            results = {}
            for name, passes in tests.items():
                if passes:
                    events[name].clear()
                if name == "hybrid" and not hit:
                    with patch.object(verify_motion, "observe", forty):
                        raw = engines[name].read(scene)
                else:
                    raw = engines[name].read(scene)
                results[name] = raw
                if passes:
                    assert events[name] == (
                        ["hit"] if hit else ["miss"] + ["bsp"] * passes
                    ), (i, name, events[name], hit)
                    if hit or passes == 1:
                        assert raw[0] == results["before"][0], (i, name)
                    if name == "hybrid" and hit:
                        assert raw == results["dense160"]
                    if name == "dense160" and not hit:
                        assert raw == results["before"]
                maps[name] = (
                    np.frombuffer(raw[1] + raw[2], "u1").reshape(2, 14, 20).copy(),
                    raw[3],
                )
            # All three renderers can draw a native switch. Remove the union
            # of those cells, since the assisted player inherits switches.
            panel = np.zeros((14, 20), bool)
            for (t, a), _ in maps.values():
                panel |= (a & 8 != 0) & (np.isin(t, LEVER) | (a & 7 == 4))
            valid = (~panel).repeat(8, 0).repeat(8, 1)
            ref = dec.draw(player.projector.maps[pred[i]], 0)
            row = dict(draw=i, hit=int(hit), samples=int(valid.sum()))
            for name, (p, light) in maps.items():
                p[:, panel] = np.array([[2], [0]])
                row[name] = int(
                    np.count_nonzero(valid & (difference(ref, dec.draw(p, light)) <= 2))
                )
            rows.append(row)
    save("holdout", rows)
    print(
        sum(r["hit"] for r in rows),
        len(rows),
        {
            name: round(
                100 * sum(r[name] for r in rows) / sum(r["samples"] for r in rows), 4
            )
            for name in tests
        },
    )


if __name__ == "__main__":
    run()
