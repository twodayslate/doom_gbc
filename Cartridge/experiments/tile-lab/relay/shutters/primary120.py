"""Offline metal finishes for the existing cache projector and atlas."""

from unittest.mock import patch

import numpy as np

import primary119
import studio

OUT = primary119.OUT.parent / "shutters"


def pressure_plate(face, u, h, width):
    """Give the steel broad midtones with a separate shadow and glint at the edges."""
    x = u % width
    edge = np.minimum(x, width - 1 - x)
    lamp = 36 if width == 128 else 20
    gray = face[:, :, 0].astype("i4")
    # Only change neutral metal. Preserve the emissive glass and warning band.
    solid = (gray == face[:, :, 1]) & (gray == face[:, :, 2])
    metal = (edge > 11) & (h > 14) & solid
    gray[metal & (abs(gray - 100) < 30)] = 91
    gray[(h < 20) & (h > 10)] += 13
    gray[edge < 7] += 10
    gray[metal & (x % 8 == 2)] -= 8
    gray[metal & (x % 8 == 3)] += 6

    # Recess for the lens, including the rolled lip below it.
    gray[(abs(x - lamp) <= 6) & (h >= 39) & (h < 46)] -= 19
    gray[
        (abs(x - lamp) <= 8) & (h > 38) & (h <= 74) & ((x == lamp + 7) | (h == 39))
    ] = 153

    if width == 128:
        # The wide door has two vents and a raised access panel to the right.
        gray[metal & (x >= 13) & (x < 46) & (h >= 20) & (h < 33) & (h % 4 == 0)] -= 15
        gray[((x == 54) | (x == 106) | (x == 101)) & (h >= 24) & (h <= 71)] = 144
        for lip in (28, 49):
            inside = (x >= 65) & (x < 95) & (h >= lip) & (h <= lip + 14)
            gray[inside & (h <= lip + 3)] = 110
            gray[inside & ((x == 94) | (h == lip))] = 144
            gray[inside & ((x == 65) | (h == lip + 14))] = 45
            gray[inside & (h == lip + 4) & (x >= 70) & (x < 90)] = 51
        gray[(h >= 24) & (h <= 29) & (x >= 59) & (x <= 100)] = 91
        gray[(h == 24) & (x >= 59) & (x <= 100)] = 136
        gray[(h == 28) & (x >= 65) & (x <= 94)] = 136

    # Lower flange, rivets and rail joints. All dimensions are in material space.
    gray[h == 13] = 195
    gray[h == 14] = 80
    gray[(h >= 4) & (h < 10) & (edge < 16)] = 117
    for center in (20, 48, 107) if width == 128 else (10, 53):
        for n in (16, 39, 69):
            radius_sq = (x - center) ** 2 + (h - n) ** 2
            gray[(radius_sq <= 5) & (h <= n)] = 69
            gray[(radius_sq <= 5) & (h > n)] = 149
    gray[(edge == 4) & (h % 16 < 3)] = 141
    gray[(edge == 4) & (h % 16 > 12)] = 60
    face[solid] = np.clip(gray[solid, None], 25, 248)


def finish(tex):
    row, u = np.indices((128, 128))
    h = 127 - row
    pressure_plate(tex[19], u, h, 128)
    pressure_plate(tex[9], u, h, 64)
    # The recessed side returns receive less light than the face.
    tex[21] = tex[21] * 0.87
    # The stationary shutter has alternating ribs and a recessed pull.
    x = u % 64
    gate = tex[23].astype("i4")
    gate[(x >= 46) & (x <= 49) & (h >= 18) & (h <= 37)] -= 10
    gate[(x == 46) & (h >= 18) & (h <= 37)] = 65
    gate[(x == 54) & (h >= 18) & (h <= 37)] = 176
    gate[(x >= 44) & (x <= 56) & (h >= 17) & (h <= 39)] += 11
    gate[(h <= 16) & (h >= 11)] += 11
    gate[(h >= 16) & (h <= 74)] += 6
    gate[(x % 16 == 10) & (h > 16) & (h < 80)] -= 10
    gate[h == 16] = 83
    gate[h == 17] = 133
    tex[23] = gate.clip(0, 248)


def apply(data):
    geometry = studio.geometry

    def surface(*args, **kwargs):
        assert kwargs.get("aligned")
        world = geometry(*args, **kwargs)
        finish(world[-1])
        return world

    with (
        patch.object(primary119, "OUT", OUT),
        patch.object(studio, "geometry", surface),
    ):
        return primary119.apply(data)
