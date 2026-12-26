"""How much of the unseen route repeats at each horizontal strip length?

These are offline tile matches only. No runtime lookup and no inferred depth.
"""

import struct
import numpy as np
import delta
import liquid
from trial import OUT, save, expanded
from expand import subset


def sections(maps, width):
    # Try each nonoverlapping target strip against all full source windows
    # in the same screen row. Keep palette, flip and tile bank in the key.
    tiles = maps[:, 0].astype("<u2") + 256 * maps[:, 1].astype("<u2")
    return np.lib.stride_tricks.sliding_window_view(tiles, width, axis=2)


def compare(name, source, target):
    for width in (20, 10, 5, 4, 2, 1):
        a, b = sections(source, width), sections(target, width)[:, :, ::width]
        hits, total = 0, 0
        for y in range(14):
            known = {v.tobytes() for v in a[:, y].reshape(-1, width)}
            want = b[:, y].reshape(-1, width)
            hits += sum(v.tobytes() in known for v in want)
            total += len(want)
        yield dict(
            trial=name,
            tiles=width,
            matched=hits,
            tested=total,
            pct=round(100 * hits / total, 3),
        )


def run():
    poses = [
        (struct.unpack("<HHBBB", r[:7].tobytes()), r[8:].tobytes())
        for r in np.load(OUT / "holdout.npy")
    ]
    route = (
        np.array(delta.project(poses), "<u2")
        .view("u1")
        .reshape(-1, 14, 20, 2)
        .transpose(0, 3, 1, 2)
        .copy()
    )
    old = subset(324)[2]
    content = list(compare("P", old, route))
    _, maps = expanded()
    content.extend(compare("expanded", maps, liquid.apply(route, poses)))
    save(content, "reuse.csv")


if __name__ == "__main__":
    run()
