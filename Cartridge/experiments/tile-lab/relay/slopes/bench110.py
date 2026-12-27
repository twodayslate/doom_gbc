"""Compare the v109 cartridge with the height projection trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench102
import bench107
import bench109
from compile_relay import PAGE, checksum

BEFORE = bench109.OUT / "both.gbc"
OUT = bench109.OUT.parent / "slopes"
PIN = "1729490eb958f179c4a55404b71605a50ad60de93d2245208a774b56b47af45f"
VARIANTS = ("ray", "wall", "floor", "combined", "both")
BANKS = (20, 115, 238)


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Height projection"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes in the ray, raster and scheduling banks."""
    from build110 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous)
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # The linker updates the two cartridge checksum bytes at 334 and 335.
    # The two immediates in v106's fixed helper select the update window.
    assert rom[:0xF4] == previous[:0xF4] and rom[0xF5] == previous[0xF5]
    assert rom[0xF7:334] == previous[0xF7:334]
    start = 336
    for bank in BANKS:
        assert start <= bank * PAGE < len(rom)
        assert rom[start : bank * PAGE] == previous[start : bank * PAGE]
        start = (bank + 1) * PAGE
    assert rom[start:] == previous[start:]
    bench109.check_layout(previous)


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v109 module constants.
        import bench97

        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout),
            patch.object(bench97, "check_cells", bench107.check_cells),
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
        import build109
        import build110

        check = verifyqueue98.check

        def schedule(rom, route, after):
            timing = build110 if after else build109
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
            )

        with patch.multiple(
            verifyqueue98, BEFORE=BEFORE, PIN=PIN, OUT=folder, check=schedule
        ):
            return verifyqueue98.run()
    if task == "stages":
        import stages94

        original = stages94.capture

        def capture(rom, cases):
            # Moving the low clamp out of line shifts the hidden exit by one byte.
            # Attribute both hidden ceiling exits to the floor test.
            pc = 0x4C83 if sha256(rom).hexdigest() == PIN else 0x4C82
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
    # Reuse the gameplay, comparison and video probes with v109 as the
    # reference. Keep layout checks outside the temporary override.
    with patch.multiple(
        bench109,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        return bench109.run(task, folder, candidate)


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
