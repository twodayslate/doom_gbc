"""Verify the final linked bytes and the v120 contracts."""

import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
from unittest.mock import patch

import axialcheck121
import behind121
import check120
import check_rays90
import mask121
import motion121
import project121
import sprite121
import view121
from build121 import OUT, TARGET
from columns102 import save

VERIFY = dict(
    behind=behind121.verify,
    axial=axialcheck121.verify,
    sprite=sprite121.verify,
    gate=motion121.verify,
    mask=mask121.verify,
    project=project121.verify,
    view=view121.verify,
)
TESTS = (
    "primary",
    "cycles",
    "rays",
    "native",
    "reuse",
    "schedule",
    "split",
    "missions",
    "modes",
    "projection",
    "atlas",
)


def check(name):
    if name in VERIFY:
        rom = TARGET.read_bytes()
        stats = VERIFY[name](rom)
        save(OUT / f"check-{name}.csv", [dict(sha256=sha256(rom).hexdigest(), **stats)])
        print(name, stats, flush=True)
    else:
        with (
            patch.multiple(check120, TARGET=TARGET, OUT=OUT),
            patch.object(
                check_rays90, "exercise", partial(check_rays90.exercise, single_phase=2)
            ),
        ):
            check120.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(check, sys.argv[1:] or (*TESTS, *VERIFY)))
