"""Refit door cells in the paired camera cache, preserving native depth data."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import check_link
from art119 import STRIPE, GROOVE, FLANGE
from cartridges import encode
from compare_grid90 import GRID_HIT
from encode import cells
import linker
import load91
from motion import dictionary
from native import pixels
from precompute import BASE, OUT as WIDE, WAD, load, views
from shared import SLOTS, NATIVE_COLORS
import studio
from test_episode_consistency import Mission, Wad

OUT = WIDE.parent / "doors"
SOURCE = WIDE / "full"
ATLAS = 498 * 16384
# Only use explicit extension patterns installed by the mode-9 atlas loader.
# The hazard band has its own coherent phase across each row.
METAL = (GROOVE[0], FLANGE[0])
RED = [[9, 2, 2], [12, 11, 11], [19, 2, 2], [28, 5, 4]]


def patterns(data):
    ids = SLOTS + [(8, i) for i in METAL]
    atlas = np.frombuffer(data, "u1", 3840, ATLAS)
    extra = np.frombuffer(data, "u1", load91.SIZE, load91.OFFSET).reshape(-1, 16)
    tiles = np.concatenate([pixels(atlas), pixels(extra[np.array(METAL) - 227])])
    assert len(ids) == len(tiles)
    # Steel, relit neutral (always level zero on a primary hit), bronze and
    # the existing HUD digits. Only palette 4 has a real red next to gray.
    ramps = np.frombuffer(data, "<u2", 20, ATLAS + 3840).reshape(5, 4)
    ramp = np.zeros((8, 4, 3), "i4")
    ramp[NATIVE_COLORS] = (ramps[:, :, None] >> [0, 5, 10]) & 31
    ramp[4] = RED
    slots = np.array([2, 5, 1, 4], "u1")
    table, op, norm = dictionary(tiles, ramp[slots])
    item = np.arange(len(table))
    bank, index = np.asarray(ids, "u1")[item % len(ids)].T
    flip = (item // len(ids) % 4).astype("u1") << 5
    pal = slots[item // (4 * len(ids))]
    # Bank 1 palette 4 belongs to the interactive panel. HUD palette 4 on
    # a base bank-zero slot is a lamp, never a relocated panel or a key.
    norm[(bank == 8) & (pal == 4)] = np.inf
    return index, bank | flip | pal, op, norm


def fit(rgb, coverage, atlas):
    index, attr, op, norm = atlas
    # Mark surfaces from the very same intersections that supply texture
    # coordinates. No camera or screen position is part of the selection.
    src = rgb.astype("f")
    lights = coverage[:, :, 1].astype("f") / 255
    # Give a small lamp sufficient chroma to survive the tile-wide fit.
    src[:, :, 0] = np.maximum(src[:, :, 0], 152 * lights)
    errors = src.reshape(-1, 192) @ op + norm
    red = (attr & 7) == 4
    errors[np.ix_(lights.sum(1) < 2, red)] = np.inf
    selected = errors.argmin(axis=1)
    return np.stack([index[selected], attr[selected]], axis=1)


def band(masks, rgb):
    """One phase-consistent diagonal stripe per visible projected band.

    Pick the row at the band midpoint, including when the band straddles
    two tile rows. Distant thin bands stay with the ordinary color fit.
    """
    stripes = masks[..., 2].reshape(-1, 112, 20, 8).mean(-1) / 255
    selected = np.zeros((len(masks), 14, 20), "u1")
    for frame, x in zip(*np.nonzero(stripes.sum(1) >= 3), strict=True):
        line = stripes[frame, :, x]
        changes = np.diff(np.r_[0, line > 0, 0])
        for start, end in zip(
            np.flatnonzero(changes == 1), np.flatnonzero(changes == -1), strict=True
        ):
            if line[start:end].sum() >= 3:
                # Rotate 180° to move the stripe from rows 0–4 to 3–7
                # without changing its slope. Fit the remaining fragments
                # as steel so they cannot become a second broken stripe.
                row, phase = divmod(start + end, 16)
                selected[frame, row, x] = STRIPE[1] | (96 if phase >= 8 else 0)
                group = frame, slice(start, end), slice(8 * x, 8 * x + 8)
                rgb[group][masks[group][..., 2] > 0] = 88
    return selected


def project(data, rows, original):
    wad = Wad(WAD)
    world = studio.geometry(Mission(BASE.read_bytes(), wad, 1), wad, aligned=True)
    with TemporaryDirectory() as d, patch.object(studio, "D", Path(d)):
        lib = studio.compile_projection()
    keys = list(views(rows, False))
    atlas = patterns(data)
    planes = original.copy()
    affected = np.zeros((len(keys), 14, 20), bool)
    for i in range(0, len(keys), 64):
        poses, states = zip(*keys[i : i + 64], strict=True)
        heights = (
            np.frombuffer(b"".join(states), "i1")
            .reshape(len(poses), -1, 2)
            .astype("i4")
            * 8
        )
        args = dict(world=world, replay=(poses, heights), width=160)
        masks = studio.render("hangar", 2, lib, **args, mask=True)
        m = cells(masks)
        live = m[:, :, 0].any(1)
        if not live.any():
            continue
        active = live.reshape(-1, 14, 20)
        affected[i : i + len(poses)] = active
        image = studio.render("hangar", 2, lib, **args)
        stripes = band(masks, image)
        rgb = cells(image)
        target = planes[i : i + len(poses)].transpose(0, 2, 3, 1)
        for chunk in np.array_split(np.flatnonzero(live), (live.sum() + 1023) // 1024):
            target[np.unravel_index(chunk, active.shape)] = fit(
                rgb[chunk], m[chunk], atlas
            )
        target[stripes != 0, 0] = STRIPE[0]
        target[stripes != 0, 1] = stripes[stripes != 0]
    changed = (planes != original).any(1)
    assert not (changed & ~affected).any()
    assert np.all((planes[:, 1] & 15) != 12)
    stats = dict(
        cameras=len(keys),
        affected_cameras=affected.any((1, 2)).sum(),
        changed_cameras=changed.any((1, 2)).sum(),
        affected_cells=affected.sum(),
        changed_cells=changed.sum(),
        stripe_cells=((planes[:, 1] & 7) == 7).sum(),
        lamp_cells=((planes[:, 1] & 7) == 4).sum(),
    )
    return planes, stats


def apply(data):
    rows = load(SOURCE)
    old = np.load(SOURCE / "maps160.npy")
    planes, stats = project(data, rows, old)
    # Reuse the dense lossless encoder, including its guard witnesses and
    # off-limits combat/audio bytes. Reject overlaps with later patches.
    original = np.frombuffer((WIDE / "dense160.gbc").read_bytes(), "u1")
    revised, counts = encode(rows, planes)
    src = np.frombuffer(revised, "u1")
    dst = np.frombuffer(data, "u1")
    changed = original != src
    changed[334:336] = False  # Final linker computes the global checksum.
    assert not changed[: 256 * 16384].any()
    assert np.array_equal(original[changed], dst[changed])
    dst[changed] = src[changed]
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "maps160.npy", planes)
    stats.update(map_bytes=counts["maps"], paired_free=counts["unused"])
    return stats


def check(rom):
    """Exercise every paired decoder return in PyBoy and force guard misses."""
    rows = load(SOURCE)
    planes = np.load(OUT / "maps160.npy")
    assert planes.shape == (1336, 2, 14, 20)
    fallback = []
    camera = check_link.camera

    def observe(data):
        c = camera(data)
        for hook in (linker.BSP, GRID_HIT):
            c.gb.hook_register(*hook, fallback.append, hook)
        return c

    with patch.object(check_link, "camera", observe):
        stats = check_link.check_entries(rom, rows, planes)
    assert not fallback
    stats.update(check_link.check_transitions(rom, rows))
    assert stats["guard_misses"] == stats["restorations"] == 11
    return stats
