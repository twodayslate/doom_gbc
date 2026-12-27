"""Run the full cartridge checks against the new cache and linked bytes."""

import sys
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

import numpy as np

import build120
import check121
import grain122
import mask121
import portal122
from build122 import TARGET, OUT
from compile_relay import checksum


def mask(rom):
    # Alias repair copies the actual atlas bytes into VRAM. Give both
    # implementations identical art and compare every output byte.
    ref = bytearray(build120.TARGET.read_bytes())
    grain122.apply(ref, np.load(build120.OUT / "maps160.npy"))
    a = grain122.ATLAS
    assert ref[a : a + 3840] == rom[a : a + 3840]
    return mask121.verify(rom, reference=checksum(ref), candidate="v122")


def check(name):
    with patch.multiple(
        check121,
        TARGET=TARGET,
        OUT=OUT,
        VERIFY={**check121.VERIFY, "mask": mask, "portal": portal122.verify},
    ):
        check121.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(
            pool.map(
                check, sys.argv[1:] or (*check121.TESTS, *check121.VERIFY, "portal")
            )
        )
