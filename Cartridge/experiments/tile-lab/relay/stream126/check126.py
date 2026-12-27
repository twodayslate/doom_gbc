"""Keep the v125 contracts. Exercise the new ray, sky and crest code directly."""

import sys
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

import build125
import check121
import check125
import floor126
import kernel126
import verify110
import verify_sky126
from build126 import OUT, PIN, TARGET


def preserved(rom):
    with patch.multiple(check125, OUT=OUT, PIN=PIN, build124=build125):
        return check125.preserved(rom)


def projection(rom):
    with patch.object(check125, "build124", build125):
        return check125.projection(rom)


def mask(rom):
    return {
        key.replace("_v125_", "_v126_"): value
        for key, value in check125.mask(rom).items()
    }


def transitions(rom):
    old = build125.TARGET.read_bytes()
    paths = list(verify110.cases())
    extra = list(floor126.cases())
    for cases in (paths, extra):
        assert verify110.draw(old, cases) == verify110.draw(rom, cases)
    return dict(
        cases=len(paths) + len(extra), original=len(paths), crests=len(extra), changed=0
    )


VERIFY = dict(
    check125.VERIFY,
    preserved=preserved,
    mask=mask,
    ray=kernel126.verify,
    bands=projection,
    transitions=transitions,
    sky=verify_sky126.verify,
)


def check(name):
    with patch.multiple(check121, TARGET=TARGET, OUT=OUT, VERIFY=VERIFY):
        check121.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(check, sys.argv[1:] or (*check121.TESTS, *VERIFY)))
