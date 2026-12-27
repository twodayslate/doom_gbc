"""Verify the v123 cartridge with the original paired maps and real door guards."""

import sys
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

import build122
import check121
import check122
import coverage123
import decode123
import fan123
import fast123
import grain122
import mask121
import portal122
import surface123
from build123 import OUT, TARGET

MAP_PIN = "87d2096553d58760ddc33cc04357e21a31dc194034faeb5f1f5259fd17a88917"


def mask(rom):
    # The v122 atlas is shared. Retain the independent v120 reference and
    # test with identical art, labeling the candidate's cycle counts correctly.
    verify = mask121.verify

    def compare(rom, *, reference, candidate):
        return verify(rom, reference=reference, candidate="v123")

    with patch.object(mask121, "verify", compare):
        return check122.mask(rom)


def preserved(rom):
    maps = (OUT / "maps160.npy").read_bytes()
    assert sha256(maps).hexdigest() == MAP_PIN
    assert maps == (build122.OUT / "maps160.npy").read_bytes()
    old = build122.TARGET.read_bytes()
    start = grain122.ATLAS
    assert rom[start : start + 3880] == old[start : start + 3880]
    return dict(map_hash=MAP_PIN, shared_tiles=240, primary_palettes=5)


VERIFY = {
    **check121.VERIFY,
    "mask": mask,
    "portal": portal122.verify,
    "preserved": preserved,
    "coverage": coverage123.verify,
    "fast": fast123.verify,
    "fan": fan123.verify,
    "decode": decode123.verify,
    "surface": surface123.verify,
}


def check(name):
    with patch.multiple(check121, TARGET=TARGET, OUT=OUT, VERIFY=VERIFY):
        check121.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(check, sys.argv[1:] or (*check121.TESTS, *VERIFY)))
