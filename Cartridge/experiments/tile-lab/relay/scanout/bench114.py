"""Compare the v113 cartridge with the display scheduling trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from build114 import BEFORE, OUT, PIN, VARIANTS, SELECT, BASELINE, link
from unittest.mock import patch

import bench98
import bench102
import bench113
from bench111 import check_cells
from compile_relay import PAGE, checksum


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Display scheduling"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the exact schedule and every unchanged byte outside the patch sites."""
    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous) and rom == link(previous)
    assert checksum(bytearray(rom)) == rom
    end = 0
    for bank, lo, hi in (
        (0, 0xF4, 0xF7),
        (0, 334, 336),
        (0, 0x160C, 0x160F),
        (238, 0x588C, 0x58AC),
        (238, 0x7773, 0x7774),
        (238, 0x7776, 0x7779),
        (238, 0x7781, 0x7782),
        (238, 0x778C, 0x7790),
        (238, 0x7FE7, 0x7FE8),
        (244, 0x76FE, 0x7701),
        (247, 0x5504, 0x5507),
        (247, 0x5649, 0x564C),
        (247, 0x572E, 0x5731),
        (247, 0x5A25, 0x5A4A),
    ):
        base = max(0, bank - 1) * PAGE
        assert end <= base + lo and rom[end : base + lo] == previous[end : base + lo]
        end = base + hi
    assert rom[end:] == previous[end:]
    bench113.check_layout(previous)


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v113 module constants.
        import bench97

        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout),
            patch.object(bench97, "check_cells", check_cells),
        ):
            return bench98.run(task, folder)
    if task == "resume":
        from columns102 import save
        from verifyresume106 import run as resume

        after = (folder / "both.gbc").read_bytes()
        check_layout(after)
        rows = [
            dict(build=label, **r, sha256=sha256(rom).hexdigest())
            for label, rom in (("before", BEFORE.read_bytes()), ("after", after))
            for r in resume(rom)
        ]
        return save(folder / "resume.csv", rows)
    if task == "queuecheck":
        import verifyqueue98
        from trials114 import queue

        def schedule(rom, route, after):
            return queue(rom, route, *(SELECT if after else ("", *BASELINE)))

        with patch.multiple(
            verifyqueue98, BEFORE=BEFORE, PIN=PIN, OUT=folder, check=schedule
        ):
            return verifyqueue98.run()

    # Keep the v113 linker constants intact during recursive layout checks.
    with patch.multiple(
        bench113,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        return bench113.run(task, folder, candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        nargs="?",
        default="compare",
        choices=(
            "shorecheck",
            "resume",
            "flightcheck",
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
