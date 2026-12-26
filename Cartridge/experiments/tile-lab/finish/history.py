"""Feed every camera in the historical first-map run through both native renderers.

Use a fixed stride of twelve for the desktop comparison. Exclude interactive
panels from this color score because the desktop inherits those from the ROM.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
import studio
from audit import BASE, ROM, OUT, save
from capture90 import LiveHangar, WAD
from moving import Decoder, camera_key
from replay import camera_history
from score import difference
from shared import LEVER
from verify_motion import Reference


def measure(path):
    scenes = camera_history(OUT)
    with TemporaryDirectory(dir=OUT) as folder, patch.object(studio, "D", Path(folder)):
        live = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    old = Decoder(BASE)
    new = Decoder(path)
    prev = Reference(BASE, BASE)
    curr = Reference(path, path)
    rows = []
    count = 0
    try:
        for i, state in enumerate(scenes):
            before, after = prev.read(state), curr.read(state)
            assert before[0] == after[0] and before[3] == after[3], i
            count += (len(after[0]) - 101) // 3
            if i % 12:
                continue
            k = camera_key(state, live.sectors)
            live.projector.prepare([k])
            ref = old.draw(live.projector.maps[k], 0)
            tin = np.frombuffer(before[1], "u1")
            attr = np.frombuffer(before[2], "u1")
            panel = (attr & 8 != 0) & (np.isin(tin, LEVER) | (attr & 7 == 4))
            valid = (~panel).reshape(14, 20).repeat(8, 0).repeat(8, 1)
            row = dict(draw=i, samples=int(valid.sum()))
            for name, src, dec in [("before", before, old), ("after", after, new)]:
                a = np.frombuffer(src[1] + src[2], "u1").reshape(2, 14, 20).copy()
                np.testing.assert_array_equal(
                    a.reshape(2, -1)[:, panel], np.stack([tin, attr])[:, panel]
                )
                a.reshape(2, -1)[:, panel] = np.array([[2], [0]])
                delta = difference(ref, dec.draw(a, src[3]))
                row[name] = int(np.count_nonzero(valid & (delta <= 2)))
            rows.append(row)
    finally:
        prev.c.gb.stop(save=False)
        curr.c.gb.stop(save=False)
    print("geometry", len(scenes), count, "sampled", len(rows), flush=True)
    print(
        [
            100 * sum(r[t] for r in rows) / sum(r["samples"] for r in rows)
            for t in ("before", "after")
        ],
        flush=True,
    )
    return rows


if __name__ == "__main__":
    save("history", measure(ROM))
