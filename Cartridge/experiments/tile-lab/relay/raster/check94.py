"""Check grid draws, sprite support and depth against the v93 posts ROM.

By default this runs 363 fixed poses. The optional 512-pose sweep and the
cartridge checks write separate CSVs beside the candidate.
"""

import argparse
from pathlib import Path
from unittest.mock import patch

import bench94
import check92
import check93


def run(path, *, sweep=False, full=False):
    with bench94.settings(path.parent), patch.object(check93, "BEFORE", bench94.BEFORE):
        if full:
            check92.run(path)
        if full or not sweep:
            check93.run(path)
        if full or sweep:
            check93.run(path, use_sweep=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=bench94.OUT / "both.gbc")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--sweep", action="store_true", help="only run the sector and door sweep"
    )
    modes.add_argument(
        "--all", action="store_true", help="run cartridge checks and both pose suites"
    )
    args = parser.parse_args()
    run(args.path, sweep=args.sweep, full=args.all)
