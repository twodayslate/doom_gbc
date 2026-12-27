"""Compare the v111 cartridge with the floor projection trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench102
import bench111
from compile_relay import PAGE, checksum

BEFORE = bench111.OUT / "both.gbc"
OUT = bench111.OUT.parent / "terraces"
PIN = "e58e3af5c305e84bad1bd98e06d30dd0a814b193d21846fc9d1bc63ff5511371"
VARIANTS = ("ramps", "drops", "rises", "combined", "both")


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Floor projection"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes in the display and renderer banks."""
    from build112 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous)
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # Only the grid deadline and cartridge checksum differ in bank 0.
    assert rom[:0xE9] == previous[:0xE9]
    assert rom[0xEA:334] == previous[0xEA:334]
    index = 233 * PAGE + 0x41E7
    assert rom[336 : 114 * PAGE + 0x4054] == previous[336 : 114 * PAGE + 0x4054]
    assert (
        rom[114 * PAGE + 0x4076 : 114 * PAGE + 0x46BD]
        == previous[114 * PAGE + 0x4076 : 114 * PAGE + 0x46BD]
    )
    assert rom[114 * PAGE + 0x46C3 : index] == previous[114 * PAGE + 0x46C3 : index]
    assert rom[index + 1 :] == previous[index + 1 :]
    bench111.check_layout(previous)


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v111 module constants.
        import bench97

        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout),
            patch.object(bench97, "check_cells", bench111.check_cells),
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
        import build111
        import build112

        check = verifyqueue98.check

        def schedule(rom, route, after):
            timing = build112 if after else build111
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
    # Reuse the gameplay, comparison and video probes with v111 as the
    # reference. Keep layout checks outside the temporary override.
    with patch.multiple(
        bench111,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        return bench111.run(task, folder, candidate)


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
