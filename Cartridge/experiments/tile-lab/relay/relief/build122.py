"""Fit the primary background in the actual cartridge color space."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import build121
import grid122
import grain122
import material122
import tint122
import primary119
import studio
from columns102 import save
from compile_relay import PAGE, checksum
from encode import cells
from motion import choose, dictionary, edge_cost
from shared import NATIVE_COLORS, SLOTS
from native import pixels
from cartridges import encode
from precompute import load, views

OUT = build121.OUT.parent / "relief"
TARGET = OUT / "relief.gbc"
PIN = "68c44213e54693262566cf0b9e45adb9e6c1dbe2bc64d3c1ca7cc475cebd60d8"


def source():
    data = bytearray(build121.TARGET.read_bytes())
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Rebuild the v121 cartridge before relighting")
    return data


def project(keys):
    *world, tags = material122.world()
    with TemporaryDirectory() as d, patch.object(studio, "D", Path(d)):
        lib = studio.compile_projection()
    for i in range(0, len(keys), 64):
        poses, states = zip(*keys[i : i + 64], strict=True)
        heights = (
            np.frombuffer(b"".join(states), "i1")
            .reshape(len(poses), -1, 2)
            .astype("i4")
            * 8
        )
        args = dict(replay=(poses, heights), width=160)
        rgb = studio.render("hangar", 2, lib, world=world, sector_light=True, **args)
        mask = studio.render(
            "hangar", 2, lib, world=(*world[:3], tags), unlit=True, **args
        )
        doors = cells(mask)[:, :, 0].any(1).reshape(-1, 14, 20)
        coverage = (cells(mask) == 255).all(1).reshape(-1, 14, 20, 3)
        yield i, rgb, doors, coverage


def atlas(data):
    offset = primary119.ATLAS
    tiles = pixels(np.frombuffer(data, "u1", 3840, offset))
    ramps = np.frombuffer(data, "<u2", 20, offset + 3840).reshape(5, 4)
    palette = (ramps[:, :, None] >> [0, 5, 10]) & 31
    cache = dictionary(tiles, palette)
    # The fourth equipment ink belongs to the status display.
    cache[2].reshape(5, 4, len(tiles))[4, :, tiles.max(1) >= 3] = np.inf
    # Reject costly high-contrast fragments which look like cracks in low-detail cells.
    tile = cache[0].reshape(-1, 8, 8, 3)
    cost = sum((np.diff(tile, axis=axis) ** 2).sum((1, 2, 3)) for axis in (1, 2))
    cache[2][:] += cost * 0.12
    cache[2].reshape(5, 4, len(tiles))[:, :, list(grain122.INK)] = np.inf
    return cache, edge_cost(cache[0])


def fit(rgb, cache, pen):
    index = choose(rgb, cache, True, pen=pen)
    banks, ids = np.array(SLOTS, dtype="u1").T
    tile = index % len(ids)
    attr = (
        banks[tile]
        | ((index // len(ids) % 4) * 32)
        | NATIVE_COLORS[index // (4 * len(ids))]
    )
    return np.stack([ids[tile], attr], axis=1).reshape(-1, 2, 14, 20).astype("u1")


def revise(data, rows, old):
    keys = list(views(rows, False))
    cache, pen = atlas(data)
    planes = old.copy()
    protected = np.zeros_like(old[:, 0], bool)
    for i, rgb, doors, coverage in project(keys):
        part = slice(i, i + len(rgb))
        proposed = fit(rgb, cache, pen)
        grain122.decorate(proposed, coverage)
        protected[part] = doors | np.isin(old[part, 1] & 7, (4, 6, 7))
        planes[part] = np.where(protected[part, None], old[part], proposed)
    changed = (old != planes).any(1)
    assert not changed[protected].any()
    assert not np.any((planes[:, 1] & 15) == 12)
    return planes, dict(
        views=len(keys),
        revised_views=changed.any((1, 2)).sum(),
        revised_cells=changed.sum(),
        protected_cells=protected.sum(),
    )


def replace(data, rows, old, new):
    # Compare two encodings made with the same linker. Later code, audio and
    # reserved ranges in the live cartridge must survive the relocation.
    base, prior = encode(rows, old)
    revised, counts = encode(rows, new)
    src = np.frombuffer(revised, "u1")
    dst = np.frombuffer(data, "u1")
    original = np.frombuffer(base, "u1")
    changed = original != src
    changed[334:336] = False
    assert not changed[: 256 * PAGE].any()
    assert np.array_equal(original[changed], dst[changed])
    dst[changed] = src[changed]
    return dict(
        previous_bytes=prior["maps"],
        map_bytes=counts["maps"],
        paired_free=counts["unused"],
    )


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    data = source()
    tint122.apply(data)
    rows = load(primary119.SOURCE)
    old = np.load(build121.OUT / "maps160.npy")
    grid122.apply(data)
    grain122.apply(data, old)
    new, stats = revise(data, rows, old)
    print(stats, flush=True)
    stats.update(replace(data, rows, old, new))
    result = checksum(data)
    assert len(result) == 512 * PAGE
    key = sha256(result).hexdigest()
    save(OUT / "cache.csv", [dict(sha256=key, **stats)])
    np.save(OUT / "maps160.npy", new)
    TARGET.write_bytes(result)
    print(TARGET, key, stats, flush=True)


if __name__ == "__main__":
    build()
