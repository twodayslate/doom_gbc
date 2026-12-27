"""Compare the v102 cartridge with the projection and kernel trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
from check_columns90 import cells as run_cells
import bench102
from compile_relay import PAGE, checksum

BEFORE = bench102.OUT / "both.gbc"
OUT = bench102.OUT.parent / "project"
PIN = "2596ca7d4a6f32c665ccfeabac98007b43ea6b1d4403492620e8dc4bb430e28f"
VARIANTS = ("planes", "kernel", "geometry", "timing", "both")
BANKS = (20, 115, 238)


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Projection and clipping"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes only in the renderer and scheduler."""
    from build103 import link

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
    bench102.check_layout(previous)


def check_cells(images):
    """Run both CPU probes with v103's new kernel size and ReadCell entry."""
    from kernel103 import patch as install

    offset = 20 * PAGE
    old = BEFORE.read_bytes()
    new = install(old)
    grid = bytearray(images["grid"])
    # Three added bytes precede ReadCell. Verify the reader itself is
    # identical before transplanting the kernel to the reference dispatcher.
    assert grid[offset + 0x309 : offset + 0x318] == new[offset + 0x30C : offset + 0x31B]
    assert grid[offset + 0x75 : offset + 0x77] == bytes.fromhex("09 d6")
    assert new[offset + 0x75 : offset + 0x77] == bytes.fromhex("0c d6")
    length = new[offset + 0x5A]
    assert length == 211
    for lo, hi in [(0x5A, 0x5B), (0x75, 0x77), (0x300, 0x300 + length)]:
        grid[offset + lo : offset + hi] = new[offset + lo : offset + hi]
    run_cells({**images, "grid": checksum(grid)})


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v102 module constants.
        import bench97

        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout),
            patch.object(bench97, "check_cells", check_cells),
        ):
            return bench98.run(task, folder)
    if task == "queuecheck":
        import verifyqueue98
        from build103 import DEADLINE, EXTRA
        import build101

        check = verifyqueue98.check

        def schedule(rom, route, after):
            d, e = (DEADLINE, EXTRA) if after else (build101.DEADLINE, build101.EXTRA)
            return check(rom, route, True, d, e, weapon_window=build101.WINDOW)

        with patch.multiple(
            verifyqueue98, BEFORE=BEFORE, PIN=PIN, OUT=folder, check=schedule
        ):
            return verifyqueue98.run()
    with patch.multiple(
        bench102,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS,
        ChartDraw=ChartDraw,
    ):
        if task == "stages":
            import stages94

            original = stages94.capture

            def capture(rom, cases):
                extra = ()
                if sha256(rom).hexdigest() != PIN:
                    # A hidden ceiling goes straight to FloorPair. Keep
                    # charging both ways into that test to crossings.
                    addr = 114 * PAGE + 0x4C83
                    assert rom[addr : addr + 6] == bytes.fromhex("6b 26 d8 c3 c9 41")
                    extra = (("floor_test", (115, 0x4C83)),)
                return original(rom, cases, extra_probes=extra)

            with patch.object(stages94, "capture", capture):
                return bench102.run(task, folder, candidate)
        return bench102.run(task, folder, candidate)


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
