"""A self-contained build plan with no inspection-camera list or PC frames."""

import sys
import hashlib
import numpy as np
import precompute
import command_views
from cartridges import encode
from precompute import OUT, WIDTHS, load, save

PLAY = OUT / "play"


def compile_source(widths):
    poses = command_views.collect(precompute.collect(play=True))
    precompute.dump(poses, PLAY)
    precompute.project(widths, poses, PLAY)


def link(widths):
    poses = load(PLAY)
    sizes = []
    for width in widths:
        images = np.load(PLAY / f"maps{width}.npy")
        data, stats = encode(poses, images)
        print(width, stats, flush=True)
        (OUT / f"play{width}.gbc").write_bytes(data)
        sizes.append(
            dict(
                width=width,
                **{k: v for k, v in stats.items() if k not in ("hit", "miss")},
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
    save("play-sizes", sizes)


if __name__ == "__main__":
    widths = tuple(map(int, sys.argv[2:])) or WIDTHS
    if sys.argv[1] == "build":
        compile_source(widths)
    elif sys.argv[1] != "link":
        raise ValueError("expected build or link")
    link(widths)
