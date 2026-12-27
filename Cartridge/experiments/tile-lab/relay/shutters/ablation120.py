"""Compare the live door patches in isolation with the same v119 map data."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import bench120
from build120 import OUT, PIN, build119, checksum
from columns102 import save
from lifts120 import HZ
import phase120
import rails120
import speed120


def compare():
    source = build119.TARGET.read_bytes()
    assert sha256(source).hexdigest() == PIN
    for name in ("v119", "stripe", "rails", "reuse", "fractional", "combined"):
        data = bytearray(source)
        if name != "v119":
            phase120.apply(data)
        if name not in ("v119", "stripe"):
            rails120.apply(data)
        if name in ("reuse", "fractional", "combined"):
            speed120.apply(data, redraw=name != "reuse")
        if name == "fractional":
            # Bypass the cache while retaining the fractional projection.
            for pc in (0x4098, 0x460E):
                p = phase120.RASTER + pc
                data[p : p + 3] = source[p : p + 3]
        with TemporaryDirectory() as d:
            root = Path(d)
            (root / "after").mkdir()
            rom = root / "motion.gbc"
            result = checksum(data)
            rom.write_bytes(result)
            with (
                patch.dict(bench120.ROMS, after=rom),
                patch.object(bench120, "OUT", root),
            ):
                flips, frames = bench120.opening("after", False)
                observed, screen = bench120.opening("after", True)
                assert observed == flips and np.array_equal(frames, screen)
        yield dict(
            variant=name,
            sha256=sha256(result).hexdigest(),
            first_lcd=flips[0] + 1,
            last_flip=flips[-1],
            distinct_updates=len(flips),
            fps=round(HZ * len(flips) / flips[-1], 3),
            flip_refreshes=" ".join(map(str, flips)),
        )


if __name__ == "__main__":
    save(OUT / "ablation.csv", list(compare()))
