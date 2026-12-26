"""Isolate the material, atlas and strip changes at matched grid poses."""

from dataclasses import replace
from hashlib import sha256
from unittest.mock import patch
import numpy as np

import bench91 as b
import build91
import compare_grid90 as grid
import walls91
from score import pair, difference


def run():
    source = b.ROMS["floors"].read_bytes()
    t = walls91.compile_tiles(source)
    new = build91.link(source, t)
    assert new == b.ROMS["both"].read_bytes()
    files = {"floors": b.ROMS["floors"]}
    for name, data in [
        (
            "stock-fit",
            build91.link(source, walls91.compile_tiles(source, original=True)),
        ),
        ("basic240", build91.link(source, replace(t, resident=t.standard))),
        ("all-new", build91.link(source, t, original_trial=True)),
    ]:
        files[name] = b.OUT / (name + ".gbc")
        files[name].write_bytes(data)
    files["both"] = b.ROMS["both"]
    with patch.object(b, "ROMS", files), b.experiment():
        cases = [s for s in grid.shots()[0] if s.background]
        ref = np.stack(
            [pair(s.pc, np.zeros((112, 160, 3), "u1"), "pc-4x4")[0] for s in cases]
        )
        rows = []
        for tag, path in files.items():
            frames, _, counts = grid.capture(tag, cases, "forced")
            assert all(r["grid"] == 2 and r["live"] == 0 for r in counts.values())
            rendered = np.stack([frames[s.name] for s in cases])
            delta = difference(ref, rendered)
            if tag == "basic240":
                old = rendered
            rows.append(
                dict(
                    build=tag,
                    pc4=round(float((delta <= 2).mean()) * 100, 5),
                    exact=round(float((delta == 0).mean()) * 100, 5),
                    **{
                        s.name: round(100 * float((d <= 2).mean()), 4)
                        for s, d in zip(cases[:7], delta[:7], strict=True)
                    },
                    sha256=sha256(path.read_bytes()).hexdigest(),
                )
            )
        rows[-1]["vs_240_pct"] = round(float((rendered != old).any(-1).mean()) * 100, 5)
        for row in rows[:-1]:
            row["vs_240_pct"] = ""
        grid.save("atlas", rows)
        print(rows[-1])


if __name__ == "__main__":
    run()
