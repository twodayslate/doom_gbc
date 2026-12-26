"""Check center rays, both light-independent axes, and a moving portal.

Run from Cartridge with the same environment as the width survey. The RGB
test uses an analytic scene. The liquid check uses the existing v90 fixture.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import liquid
import studio
from shared import Projector

WIDTHS = (20, 40, 80, 160)


def planes():
    # The near wall opens onto the far wall. Full-bright test textures put
    # each ray's U, V and wall identity directly into its RGB sample.
    sectors = np.array([[-192, 192, 0, 0, 128]] * 2, "i4")
    sides = np.array([[0, 14, 0, 0, 0], [1, 0, 0, 0, 0], [1, 0, 0, 13, 0]], "i4")
    lines = np.array([[41, -128, 0, 256, 0, 1], [83, -128, 0, 256, 2, -1]], "i4")
    tex = np.zeros((15, 128, 128, 3), "u1")
    tex[..., 0] = np.arange(128)
    tex[..., 1] = np.arange(128)[:, None]
    tex[..., 2] = np.arange(15)[:, None, None]
    return sectors, sides, lines, tex


def expected(width, z, panel):
    # The old 2 x 2 supersampling averages neighboring X and Y samples.
    # Each explicit width has one centered horizontal ray, still two on Y.
    count = width or 320
    u = np.floor(128 + z * ((np.arange(count) + 0.5) * 2 / count - 1)) % 128
    v = np.floor(192 - z * (56 - (np.arange(224) + 0.5) / 2) / (160 * 112 / 168)) % 128
    rgb = np.full((112, 160, 3), panel, "u1")
    x = u.repeat(160 // width) if width else u.reshape(160, 2).mean(1)
    rgb[..., 0] = np.floor(x + 0.5)
    rgb[..., 1] = np.floor(v.reshape(112, 2).mean(1) + 0.5)[:, None]
    return rgb


def check_rgb():
    world = planes()
    heights = np.tile(world[0][:, :2], (3, 1, 1))
    heights[1, 1, 1] = -192
    pose = (0, 0, 0, 0, 0)
    replay = ([pose] * len(heights), heights)
    lib = studio.compile_projection()
    for width in (None, *WIDTHS):
        got = studio.render("hangar", 2, lib, replay=replay, world=world, width=width)
        for row, (z, panel) in zip(got, [(83, 13), (41, 14), (83, 13)], strict=True):
            np.testing.assert_array_equal(row, expected(width, z, panel))
    for invalid in (0, -1, 39, 81, 320):
        try:
            studio.render("hangar", 2, lib, replay=replay, world=world, width=invalid)
        except ValueError:
            continue
        raise AssertionError(invalid)

    # Camera comparisons must be independent of the preceding camera.
    rng = np.random.default_rng(45)
    tiles = rng.integers(0, 256, (240, 16), "u1")
    palette = rng.integers(0, 32768, (5, 4), "u2")
    with patch.object(studio, "compile_projection", return_value=lib):
        p = Projector(tiles, palette, world)
    keys = [(pose, (h // 8).astype("i1").tobytes()) for h in heights[:2]]
    for width in WIDTHS:
        p.prepare(keys, width=width, stabilize=False)
        batch = p.maps.copy()
        for key in keys:
            p.prepare([key], width=width)
            np.testing.assert_array_equal(p.maps[key], batch[key])


def check_liquid():
    from precompute import BASE

    _, sectors, _, _ = liquid._projection(BASE)
    levels = (sectors[:, :2] // 8).astype("i1").tobytes()
    # The v90 walkway camera uses sector 60 and the raw floor byte in
    # liquid.coverage. Keep the hazard pass at the same pitch as color.
    poses = [((3824, 1278, yaw, 60, 253), levels) for yaw in range(0, 256, 16)]
    for width in WIDTHS:
        tags = liquid.coverage(poses, width=width, rom=BASE)
        step = 160 // width
        assert tags.shape == (len(poses), 112, 160, 4)
        assert tags[..., 0].any() and not tags[:, :56].any()
        assert tags.sum(-1).max() <= 4 and not (tags % 2).any()
        np.testing.assert_array_equal(tags, tags[:, :, ::step].repeat(step, axis=2))


if __name__ == "__main__":
    with TemporaryDirectory() as folder, patch.object(studio, "D", Path(folder)):
        check_rgb()
        check_liquid()
    print(
        "Center rays, desktop supersampling, sector changes, independent maps and liquid pitch passed."
    )
