"""Compare the v112 cartridge with the terminal surface trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench102
import bench112
from bench111 import check_cells
from compile_relay import PAGE, checksum

BEFORE = bench112.OUT / "both.gbc"
OUT = bench112.OUT.parent / "jambs"
PIN = "ab5ef90501d00d427308974f294c207a8898adddff721dd807ef7e5858e74a84"
VARIANTS = ("ceilings", "walls", "risers", "combined", "both")


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Terminal surfaces"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes in the display and renderer banks."""
    from build113 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous)
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # Checksum, projection code, line-147 branch and its eleven-byte guard.
    assert rom[:334] == previous[:334]
    assert rom[336 : 115 * PAGE] == previous[336 : 115 * PAGE]
    gate = 243 * PAGE
    assert rom[116 * PAGE : gate + 0x76FE] == previous[116 * PAGE : gate + 0x76FE]
    assert rom[gate + 0x7701 : gate + 0x7FD9] == previous[gate + 0x7701 : gate + 0x7FD9]
    assert rom[gate + 0x7FE4 :] == previous[gate + 0x7FE4 :]
    bench112.check_layout(previous)


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v112 module constants.
        import bench97

        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout),
            patch.object(bench97, "check_cells", check_cells),
        ):
            return bench98.run(task, folder)
    if task == "shorecheck":
        import verifyshore102

        with patch.multiple(verifyshore102, BEFORE=BEFORE, PIN=PIN, OUT=folder):
            return verifyshore102.run()
    if task == "resume":
        from columns102 import save
        from verifyresume106 import run as resume

        after = (folder / "both.gbc").read_bytes()
        check_layout(after)
        rows = []
        for label, data in (("before", BEFORE.read_bytes()), ("after", after)):
            digest = sha256(data).hexdigest()
            for row in resume(data):
                print(label, row)
                rows.append(dict(build=label, **row, sha256=digest))
        return save(folder / "resume.csv", rows)
    if task == "queuecheck":
        import verifyqueue98
        import build101
        import build112
        import build113

        check = verifyqueue98.check

        def schedule(rom, route, after):
            timing = build113 if after else build112
            return check(
                rom,
                route,
                True,
                timing.DEADLINE,
                timing.EXTRA,
                weapon_window=build101.WINDOW,
                view_limit=timing.VIEW,
                defer_redraw=True,
                poll_line=timing.POLL,
                overlap=True,
                camera_pc=0x7622,
            )

        with patch.multiple(
            verifyqueue98, BEFORE=BEFORE, PIN=PIN, OUT=folder, check=schedule
        ):
            return verifyqueue98.run()
    if task == "stages":
        import stages94

        original = stages94.capture

        def capture(rom, cases):
            # Attribute both hidden ceiling exits to the floor test.
            pc = 0x4C82
            addr = 114 * PAGE + pc
            assert rom[addr : addr + 6] == bytes.fromhex("6b 26 d8 c3 c7 41")
            return original(rom, cases, extra_probes=(("floor_test", (115, pc)),))

        with (
            patch.object(stages94, "capture", capture),
            patch.multiple(
                bench102, BEFORE=BEFORE, PIN=PIN, OUT=folder, VARIANTS=VARIANTS
            ),
        ):
            return bench102.run(task, folder, candidate)
    # Reuse the gameplay, comparison and video probes with v112 as the
    # reference. Keep layout checks outside the temporary override.
    with patch.multiple(
        bench112,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        return bench112.run(task, folder, candidate)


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
