"""Replay the same 21 starting headings on the v125 and v126 cartridges."""

from unittest.mock import patch

import headings125
from bench126 import OUT, PIN, ROMS, digest


def run():
    assert __debug__ and digest(ROMS["before"]) == PIN
    with patch.multiple(headings125, OUT=OUT, ROMS=ROMS):
        headings125.run()


if __name__ == "__main__":
    run()
