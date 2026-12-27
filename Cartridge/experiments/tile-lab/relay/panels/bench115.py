"""Compare the v114 cartridge with the map refill and floor trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from build115 import BEFORE, OUT, PIN, VARIANTS, TIMING, link
from build114 import SELECT
from unittest.mock import patch

import bench98
import bench102
import bench114
from bench111 import check_cells
from compile_relay import PAGE, checksum


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Map refills and movement"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the exact schedule and every unchanged byte outside the patch sites."""
    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous) and rom == link(previous)
    assert checksum(bytearray(rom)) == rom
    end = 0
    for bank, lo, hi in (
        (0, 334, 336),
        (0, 0x160C, 0x160F),
        (1, 0x6BEF, 0x6C01),
        (1, 0x72E9, 0x730F),
        (1, 0x73D8, 0x7589),
        (236, 0x6115, 0x614F),
        (236, 0x6155, 0x619B),
        (236, 0x61C3, 0x61EE),
        (238, 0x7781, 0x7782),
        (238, 0x7FE7, 0x7FE8),
        (247, 0x5A25, 0x5A4A),
        (250, 0x497C, 0x49DC),
    ):
        base = max(0, bank - 1) * PAGE
        assert end <= base + lo and rom[end : base + lo] == previous[end : base + lo]
        end = base + hi
    assert rom[end:] == previous[end:]
    bench114.check_layout(previous)


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v114 module constants.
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
            return queue(rom, route, *(TIMING if after else SELECT))

        with patch.multiple(
            verifyqueue98, BEFORE=BEFORE, PIN=PIN, OUT=folder, check=schedule
        ):
            return verifyqueue98.run()

    # Keep the v114 linker constants intact during recursive layout checks.
    with patch.multiple(
        bench114,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        return bench114.run(task, folder, candidate)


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
