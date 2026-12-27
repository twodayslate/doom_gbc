"""Compare the v101 cartridge with the shore, packing and tile writer trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

import bench98
import bench101
from compile_relay import PAGE, checksum
import verifyqueue98

BEFORE = bench101.OUT / "both.gbc"
OUT = bench101.OUT.parent / "reuse"
PIN = "87d146378d2fc295c50db1d9264e73d1198bc82066542de9e56d4607994804c2"
VARIANTS = ("shore", "pack", "writer", "both")
BANKS = (116, 118, 236)


class ChartDraw(bench101.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Packing and shores"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes only in the renderer."""
    from build102 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous)
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # The linker updates the two cartridge checksum bytes at 334 and 335.
    assert rom[:334] == previous[:334]
    start = 336
    for bank in BANKS:
        assert start <= bank * PAGE < len(rom)
        assert rom[start : bank * PAGE] == previous[start : bank * PAGE]
        start = (bank + 1) * PAGE
    assert rom[start:] == previous[start:]
    bench101.check_layout(previous)


def check_queue(folder):
    # Both images use v101's weapon-aware timing policy.
    from build101 import DEADLINE, EXTRA, WINDOW

    check = verifyqueue98.check

    def schedule(rom, route, new):
        return check(rom, route, True, DEADLINE, EXTRA, weapon_window=WINDOW)

    with patch.multiple(
        verifyqueue98, BEFORE=BEFORE, PIN=PIN, OUT=folder, check=schedule
    ):
        return verifyqueue98.run()


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Keep bench101's globals intact while recursively checking the v101 link.
        with patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout):
            return bench98.run(task, folder)
    if task == "queuecheck":
        return check_queue(folder)
    with patch.multiple(
        bench101,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        if task in ("objectcheck", "starts"):
            # These v101 scripts bind their reference and destination on import.
            name = "verify_objects101" if task == "objectcheck" else "starts101"
            with patch.object(sys, "argv", [name]):
                runpy.run_module(name, run_name="__main__")
            return
        return bench101.run(task, folder, candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        nargs="?",
        default="compare",
        choices=(
            "frames",
            "queuecheck",
            "inputscheck",
            "crossings",
            "thinkcheck",
            "wallcheck",
            "writercheck",
            "objectcheck",
            "starts",
            "compare",
            "time",
            "controls",
            "scores",
            "replay",
            "summary",
            "video",
            "components",
            "speed",
            "headings",
            "profile",
            "stages",
            "records",
            "verify",
            "check",
            "live",
        ),
    )
    parser.add_argument("candidate", nargs="?", type=Path)
    args = parser.parse_args()
    if args.candidate is not None and args.task not in (
        "records",
        "thinkcheck",
        "wallcheck",
        "writercheck",
    ):
        parser.error(
            "Only records, thinkcheck, wallcheck and writercheck accept a candidate path"
        )
    run(args.task, args.candidate.parent if args.candidate else OUT, args.candidate)
