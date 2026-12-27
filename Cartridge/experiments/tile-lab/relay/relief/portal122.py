"""Test a camera on a two-sided line using only solid diagnostic colors."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import studio


def verify(rom):
    """Exercise the offline native projector independently of the cartridge art."""
    del rom
    # Two boxes meet at x=0. Red and green floors identify the active sector.
    # Blue end walls, magenta shutters and cyan risers identify the first hit.
    sectors = np.array([[0, 96, i + 1, 3, 255] for i in range(2)], "i4")
    sides = np.array([[i, 9, 4, 3, 0, 0] for i in range(2)], "i4")
    art = np.zeros((10, 128, 128, 3), "u1")
    art[1], art[2], art[3] = (128, 0, 0), (0, 128, 0), (0, 0, 128)
    art[9], art[4] = (128, 0, 128), (0, 128, 128)
    poses, levels, expected = [], [], []
    for origin in (0, 1):
        other = 1 - origin
        outward = 128 * origin
        for bounds, stop in [((0, 96), 0), ((0, 0), 5), ((64, 96), 6)]:
            h = sectors[:, :2].copy()
            h[other] = bounds
            for crossing in (True, False):
                angle = outward if crossing else 128 - outward
                poses.append((0, 0, angle, origin, 48))
                levels.append(h)
                expected.append(
                    (stop if crossing else 0, 1 + (other if crossing else origin))
                )

    with TemporaryDirectory() as tmp, patch.object(studio, "D", Path(tmp)):
        lib = studio.compile_projection()
        for a in (0, 1):
            # Reversing the directed segment also swaps its sidedefs.
            walls = np.array(
                [
                    (0, 1024 * a - 512, 0, 1024 * (1 - 2 * a), a, 1 - a),
                    (-160, -512, 0, 1024, 0, -1),
                    (160, -512, 0, 1024, 1, -1),
                ],
                "i4",
            )
            frames = studio.render(
                "portal",
                2,
                lib,
                replay=(poses, np.array(levels)),
                world=(sectors, sides, walls, art),
                width=160,
                sector_light=True,
            )
            labels = (frames > 0) @ np.array([1, 2, 4], "u1")
            for i, (stop, floor) in enumerate(expected):
                if stop:
                    assert (labels[i] == stop).all(), (a, poses[i], stop)
                else:
                    assert (labels[i, 56] == 4).all(), (a, poses[i], "wall")
                    assert (labels[i, -1] == floor).all(), (a, poses[i], "floor")
    return dict(
        portal_frames=2 * len(poses), portal_blocked=8, portal_open=4, portal_inward=12
    )
