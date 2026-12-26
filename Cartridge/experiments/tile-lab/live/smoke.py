"""Procedural stress data. Every test screen uses all five palette slots and hardware flips."""

from pathlib import Path
import numpy as np

NAMES = ("entry", "computer", "zigzag", "stairs", "walk")

out = Path("build/tile-lab/live")
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(5501)
groups = np.repeat(NAMES, [256, 256, 256, 256, 240])
maps = rng.integers(0, 240, (len(groups), 2, 14, 20), dtype="u1")
maps[:, 1] = rng.integers(0, 5, maps[:, 1].shape, dtype="u1") | (maps[:, 1] & 96)
tiles = rng.integers(0, 256, (240, 16), dtype="u1")
palette = rng.integers(0, 32768, (5, 4), dtype="<u2")
np.savez(out / "test.npz", maps=maps, tiles=tiles, palette=palette, groups=groups)
