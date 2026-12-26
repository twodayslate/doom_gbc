"""Pack the same guarded camera keys into each of the four 8 MiB trials."""

from hashlib import sha256
import sys
import numpy as np

import linker
from precompute import OUT, WIDTHS, load, save


def subset(data, cap):
    # Keep both complete yaw sweeps, the fixed cameras, and then movement.
    # No partial rotation at the walkway. It is a miss control during turns.
    groups = ["audit", "start", "computer", "walk", "climb"]
    selected = [
        i
        for group in groups
        for i, (_, _, _, g) in enumerate(data.values())
        if g == group
    ]
    ids = selected[:cap]
    keys = list(data)
    selected = {keys[i]: data[keys[i]] for i in ids}
    return ids, selected


def encode(records, planes):
    rows = {k: v[:2] for k, v in records.items()}
    grids = {k: v[2] for k, v in records.items()}
    return linker.build(rows, planes, grids)


def build(cap):
    data = load()
    ids, sel = subset(data, cap)
    stats = []
    for width in WIDTHS:
        maps = np.load(OUT / f"maps{width}.npy")[ids]
        rom, st = encode(sel, maps)
        print(width, len(ids), st, flush=True)
        (OUT / f"w{width}.gbc").write_bytes(rom)
        stats.append(
            dict(
                width=width,
                **{k: v for k, v in st.items() if k not in ("hit", "miss")},
                size=len(rom),
                sha256=sha256(rom).hexdigest(),
            )
        )
    save("sizes", stats)
    return stats


if __name__ == "__main__":
    build(int(sys.argv[1]) if len(sys.argv) > 1 else 713)
