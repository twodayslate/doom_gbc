"""Test the linked v124 image against the shared projection and graphics contracts."""

import sys
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

import angles124
import bands124
import build123
import check121
import check122
import check123
import compose124
import install124
import load91
import mask121
import surface123
from build124 import OUT, PIN, TARGET


def mask(rom):
    verify = mask121.verify

    def compare(rom, *, reference, candidate):
        return verify(rom, reference=reference, candidate="v124")

    with patch.object(mask121, "verify", compare):
        return check122.mask(rom)


def preserved(rom):
    with patch.object(check123, "OUT", OUT):
        stats = check123.preserved(rom)
    old = build123.TARGET.read_bytes()
    assert sha256(old).hexdigest() == PIN
    assert len(rom) == len(old) == 8 * 1024 * 1024
    return dict(**stats, baseline=PIN)


def surface(rom):
    # v123 also pinned the whole tile writer. Its code and control tables
    # are now replaceable. Pin the actual artwork and most recent material
    # decisions separately from the CPU implementation.
    old = build123.TARGET.read_bytes()
    regions = {
        "sector_floors": (surface123.FLOOR, 85),
        "light_ramps": (surface123.LIGHT, 24),
        "extra_tiles": (load91.OFFSET, load91.SIZE),
        "riser_tiles": (surface123.BASE + 0x4600, 512),
        "static_tiles": (surface123.BASE + 0x4C00, 2048),
        "wall_strips": (surface123.BASE + 0x6400, 7168),
    }
    for name, (pos, count) in regions.items():
        assert rom[pos : pos + count] == old[pos : pos + count], name
    return {name: count for name, (_, count) in regions.items()}


VERIFY = {
    **check123.VERIFY,
    "mask": mask,
    "preserved": preserved,
    "surface": surface,
    "angles": angles124.verify,
    "bands": bands124.verify,
    "compose": compose124.verify,
    "install": install124.verify,
}


def check(name):
    with patch.multiple(check121, TARGET=TARGET, OUT=OUT, VERIFY=VERIFY):
        check121.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(check, sys.argv[1:] or (*check121.TESTS, *VERIFY)))
