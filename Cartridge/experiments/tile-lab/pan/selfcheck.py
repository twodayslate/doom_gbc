"""Cover the maximum tile population, reduced vocabulary and stable frames."""

from pathlib import Path
import numpy as np
from bench import run


def check(size):
    work = Path("build/tile-lab/pan") / f"check-{size}"
    work.mkdir(exist_ok=True, parents=True)
    rng = np.random.default_rng(604)
    ids = np.arange(80 * 14).reshape(14, 80) % size
    attrs = rng.integers(0, 256, ids.shape, "u1") & 0x67
    attrs |= ((ids >> 8) * 8).astype("u1")
    pattern = rng.integers(0, 256, (size, 16), "u1")
    if size == 1:
        pattern.fill(0)
        attrs.fill(0)
    np.savez(
        work / "in.npz",
        maps=np.stack((ids & 255, attrs)).astype("u1"),
        tiles=pattern,
        palette=rng.integers(0, 32768, (8, 4), "<u2"),
    )
    run(work / "in.npz", work)


if __name__ == "__main__":
    for size in (240, 512, 1):
        check(size)
