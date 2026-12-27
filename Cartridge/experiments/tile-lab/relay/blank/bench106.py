"""Compare the v105 cartridge with the page scheduling trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench102
import bench103
import bench105
from compile_relay import PAGE, checksum

BEFORE = bench105.OUT / "both.gbc"
OUT = bench105.OUT.parent / "blank"
PIN = "f04bc01d0abc320c43077cc35aee345a7dcedda4038f1bbcc1521fd61ee725c6"
VARIANTS = ("redraw", "view", "actors", "combined", "both")
BANKS = (238, 242)


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Display scheduling"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes in the fixed bank helper and two gameplay banks."""
    from build106 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert len(rom) == len(previous)
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # The linker updates the two cartridge checksum bytes at 334 and 335.
    assert rom[:0xF1] == previous[:0xF1]
    assert rom[0xFE:334] == previous[0xFE:334]
    start = 336
    for bank in BANKS:
        assert start <= bank * PAGE < len(rom)
        assert rom[start : bank * PAGE] == previous[start : bank * PAGE]
        start = (bank + 1) * PAGE
    assert rom[start:] == previous[start:]
    bench105.check_layout(previous)


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v105 module constants.
        import bench97

        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_layout),
            patch.object(bench97, "check_cells", bench103.check_cells),
        ):
            return bench98.run(task, folder)
    if task == "queuecheck":
        import verifyqueue98
        import build105
        import build101
        import build106

        check = verifyqueue98.check

        def schedule(rom, route, after):
            row = check(
                rom,
                route,
                True,
                build105.DEADLINE,
                build106.EXTRA if after else build105.EXTRA,
                weapon_window=build101.WINDOW,
                view_limit=build106.VIEW if after else 0,
                defer_redraw=after,
                poll_line=build106.POLL if after else 0,
            )
            row.setdefault("view_holds", 0)
            row.setdefault("redraw_pages", 0)
            row.setdefault("polls", 0)
            row.setdefault("poll_uploads", 0)
            return row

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
        if task == "video":
            import film_grid90 as film

            # Include the measured walk-and-turn path. The shared video
            # recorder checks the LCD page flips and cache hits per path.
            with patch.object(
                film, "SCENES", {"curved": "Walking and turning", **film.SCENES}
            ):
                return bench102.run(task, folder, candidate)
        if task == "flightcheck":
            from verifyflight104 import check as verify
            from columns102 import save

            image = (folder / "both.gbc").read_bytes()
            row = verify(BEFORE.read_bytes(), image)
            save(
                folder / "flight-checks.csv",
                [dict(**row, sha256=sha256(image).hexdigest())],
            )
            print(row)
            return
        if task == "stages":
            import stages94

            original = stages94.capture

            def capture(rom, cases):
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
