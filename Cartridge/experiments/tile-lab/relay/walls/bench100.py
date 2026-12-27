"""Compare the v99 cartridge and the terminal wall trials.

All gameplay, camera and raw-output probes share the same pinned reference.
Run compare before video. Components times the two isolated changes.
"""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench99
from compile_relay import PAGE, checksum
import crossings99
import frame98
import think99
import verifyinputs98
import verifyqueue98
import verifythink99

BEFORE = bench99.OUT / "both.gbc"
OUT = bench99.OUT.parent / "walls"
PIN = "61fcc5a25449f6156ee49e3c0d81ab283207d60020320e1ee180a6b2d365a49b"
VARIANTS = ("cache", "planes", "both")


class ChartDraw(bench99.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Terminal walls"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Retain v99's guards and allow changes in bank 115 and the checksum only."""
    from build100 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    assert rom[:334] == previous[:334]
    assert rom[336 : 115 * PAGE] == previous[336 : 115 * PAGE]
    assert rom[116 * PAGE :] == previous[116 * PAGE :]
    # All v92 static guards are outside bank 115. Their original checks
    # still run through v99, whose own v98 input stays pinned throughout.
    bench99.check_layout(previous)


@contextmanager
def settings(folder=OUT):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    with patch.multiple(
        bench98,
        BEFORE=BEFORE,
        PIN=PIN,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
        check_layout=check_layout,
    ):
        yield


def sight_reference(previous):
    # verifythink99 normally installs its sight routine onto v98. Both
    # cartridges here already have it. Rebuild from v98 independently.
    assert sha256(previous).hexdigest() == PIN
    base = bench99.BEFORE.read_bytes()
    assert sha256(base).hexdigest() == bench99.PIN
    expected = think99.patch(base)
    bank = slice(think99.BANK * PAGE, (think99.BANK + 1) * PAGE)
    assert previous[bank] == expected[bank]
    return expected


def run(task, folder=OUT, candidate=None):
    probes = {
        "frames": frame98,
        "queuecheck": verifyqueue98,
        "inputscheck": verifyinputs98,
        "crossings": crossings99,
        "thinkcheck": verifythink99,
    }
    with settings(folder):
        if task == "records":
            return bench98.records(candidate or folder / "both.gbc")
        if task not in probes:
            return bench98.run(task, folder)
        probe = probes[task]
        with patch.multiple(probe, BEFORE=BEFORE, OUT=folder, PIN=PIN):
            if probe is verifythink99:
                with patch.object(probe, "patch", sight_reference):
                    return probe.run(candidate or folder / "both.gbc")
            if probe is verifyqueue98:
                # v99 and v100 both use the v98 scanline budget.
                check = probe.check

                def current_schedule(rom, route, new):
                    return check(rom, route, new=True)

                with patch.object(probe, "check", current_schedule):
                    return probe.run()
            return probe.run()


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
    if args.candidate is not None and args.task not in ("records", "thinkcheck"):
        parser.error("Only records and thinkcheck accept a candidate path")
    run(args.task, args.candidate.parent if args.candidate else OUT, args.candidate)
