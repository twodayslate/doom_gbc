"""Measure the v98 cartridge against the crossing and monster trials.

Run compare before video. Components measures the individual changes.
The v98 frame, queue and input probes use the same pair as the image tests.
"""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import check92
from compile_relay import PAGE, checksum
import frame98
import verifyinputs98
import verifyqueue98

BEFORE = bench98.OUT / "both.gbc"
OUT = bench98.OUT.parent / "crossings"
PIN = "98f33c7a4975494e830a815edb5d4cb7191f0663968171a6f35b8a243d2baa89"
VARIANTS = ("raster", "think", "both")


class ChartDraw(bench98.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Sector crossings"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom, original=check92.check_layout):
    """Validate the link and retain the v92 static guards on untouched code."""
    from build99 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # Preserve the earlier exceptions only for bytes still identical to v98.
    # CPU hooks, map comparisons and display checks see the actual candidate.
    reference = check92.PREVIOUS.read_bytes()
    legacy = bytearray(rom)
    base = (238 - 1) * PAGE
    ranges = [slice(20 * PAGE, 20 * PAGE + 0x400)]
    ranges.extend(slice(base + lo, base + hi) for lo, hi in bench98.LOOP_EDITS)
    for region in ranges:
        assert rom[region] == previous[region], region
        legacy[region] = reference[region]
    # The linked sight loop has its own byte guard in think99. Restore
    # just those instructions for the old whole-bank layout comparison.
    import think99

    sight = slice(base + think99.ENTRY, base + think99.END)
    legacy[sight] = reference[sight]
    original(checksum(legacy))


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


def run(task, folder=OUT):
    probes = {
        "frames": frame98,
        "queuecheck": verifyqueue98,
        "inputscheck": verifyinputs98,
    }
    with settings(folder):
        if task not in probes:
            return bench98.run(task, folder)
        probe = probes[task]
        with patch.multiple(probe, BEFORE=BEFORE, OUT=folder, PIN=PIN):
            if probe is verifyqueue98:
                # The old queue probe used the v97 schedule on its baseline.
                # Both sides of this comparison use the v98 scanline tests.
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
    if args.candidate is None:
        run(args.task)
    elif args.task == "records":
        with settings(args.candidate.parent):
            bench98.records(args.candidate)
    else:
        parser.error("Only records accepts a candidate path")
