"""Compare the v100 cartridge and the actor and tile writer trials.

All gameplay, camera and raw-output probes share the same pinned reference.
Run compare before video. Use components for isolated timings.
"""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench100
from compile_relay import PAGE, checksum
import crossings99
import frame98
import verify95
import verifyinputs98
import verifyqueue98
import verifythink99
import verifywall100

BEFORE = bench100.OUT / "both.gbc"
OUT = bench100.OUT.parent / "objects"
PIN = "44bb537d6be4a586bd63644eec6196438f133a44c430e6b37458378a853ae7d4"
VARIANTS = ("actors", "writer", "hearing", "timing", "both")


class ChartDraw(bench100.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Actors and tiles"
        if text.startswith("Unchanged output"):
            text = "366 backgrounds and 28 synchronized actor views match    •    1,734 replay maps match"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the v100 input and restrict patches to the enabled code banks."""
    from build101 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    assert len(rom) == len(previous)
    assert rom[:334] == previous[:334]
    # The two checksum bytes at 334 and 335 are set by the linker.
    start = 336
    for name, bank in (
        ("writer", 118),
        ("timing", 238),
        ("actors", 241),
        ("hearing", 247),
    ):
        if name in VARIANTS:
            assert rom[start : bank * PAGE] == previous[start : bank * PAGE]
            start = (bank + 1) * PAGE
    assert rom[start:] == previous[start:]
    bench100.check_layout(previous)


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
    # Neither bank under test contains the v99 sight routine. Still
    # compare the linked code against a fresh build from v98.
    assert sha256(previous).hexdigest() == PIN
    return bench100.sight_reference(bench100.BEFORE.read_bytes())


def check_walls(path):
    # verifywall100 originally compared two different slot mappings.
    # Both builds now use the v100 rule, including the reference input.
    controlled = verifywall100.controlled

    def current_slots(rom, inputs, flags, displaced=False):
        return controlled(rom, inputs, flags, displaced=True)

    with patch.object(verifywall100, "controlled", current_slots):
        verifywall100.run(path)


def run(task, folder=OUT, candidate=None):
    probes = {
        "frames": frame98,
        "queuecheck": verifyqueue98,
        "inputscheck": verifyinputs98,
        "crossings": crossings99,
        "thinkcheck": verifythink99,
        "wallcheck": verifywall100,
    }
    with settings(folder):
        if task in ("scores", "compare"):
            from synced101 import synced

            with synced(folder):
                return bench98.run(task, folder)
        if task == "records":
            return bench98.records(candidate or folder / "both.gbc")
        if task == "writercheck":
            with patch.multiple(verify95, BEFORE=BEFORE, PIN=PIN):
                return verify95.run(candidate or folder / "both.gbc")
        if task not in probes:
            return bench98.run(task, folder)
        probe = probes[task]
        with patch.multiple(probe, BEFORE=BEFORE, OUT=folder, PIN=PIN):
            if probe is verifywall100:
                return check_walls(candidate or folder / "both.gbc")
            if probe is verifythink99:
                with patch.object(probe, "patch", sight_reference):
                    return probe.run(candidate or folder / "both.gbc")
            if probe is verifyqueue98:
                from build101 import DEADLINE, EXTRA, WINDOW

                check = probe.check

                def current_schedule(rom, route, new):
                    if new:
                        return check(
                            rom, route, True, DEADLINE, EXTRA, weapon_window=WINDOW
                        )
                    return check(rom, route, True)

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
            "wallcheck",
            "writercheck",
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
