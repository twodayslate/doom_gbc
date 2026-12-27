"""Compare the v106 cartridge with the endpoint projection trials.

Run compare to gather timing, controls, scores and replay before video.
The independent tasks support collecting the same results in parallel.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench98
import bench102
from check_columns90 import cells as run_cells
import bench106
from compile_relay import PAGE, checksum

BEFORE = bench106.OUT / "both.gbc"
OUT = bench106.OUT.parent / "endpoints"
PIN = "8776a289a605cb9b76a4b2e22e886e2506e47d285dcd734ff0b9aa2820c1d50b"
VARIANTS = ("ray", "cross", "floor", "wall", "combined", "both")
BANKS = (20, 115, 238)


class ChartDraw(bench102.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Endpoint projection"
        return super().text(xy, text, *args, **kwargs)


def check_layout(rom):
    """Check the original image and permit changes in the ray, raster and scheduling banks."""
    from build107 import link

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
    bench106.check_layout(previous)


def check_cells(images):
    """Use the new resident image length for the original dispatcher probe."""
    grid = bytearray(images["grid"])
    offset = 20 * PAGE
    new = images["both"]
    # ReadCell stays at $D60C. Compare its full body to the old reader
    # before copying the candidate kernel into the reference cartridge.
    assert grid[offset + 0x309 : offset + 0x318] == new[offset + 0x30C : offset + 0x31B]
    assert grid[offset + 0x75 : offset + 0x77] == bytes.fromhex("09 d6")
    assert new[offset + 0x75 : offset + 0x77] == bytes.fromhex("0c d6")
    length = new[offset + 0x5A]
    assert 0x1B <= length <= 0xD4
    for lo, hi in ((0x5A, 0x5B), (0x75, 0x77), (0x300, 0x300 + length)):
        grid[offset + lo : offset + hi] = new[offset + lo : offset + hi]
    import check_grid90

    verify = check_grid90.verify_all

    def bounds(rom):
        # A full 64-record ray would carry H into $D8 on the final HLI.
        result = verify(rom)
        assert 0 < result["max_events"] < 64
        return result

    with patch.object(check_grid90, "verify_all", bounds):
        return run_cells({**images, "grid": checksum(grid)})


def run(task, folder=OUT, candidate=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    assert folder.resolve() != BEFORE.parent.resolve()
    if task == "check":
        # Recursive layout checks need the original v106 module constants.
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
        import build106
        import build107

        check = verifyqueue98.check

        def schedule(rom, route, after):
            timing = build107 if after else build106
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
    # Keep v106's gameplay probes, video scenes and stage accounting. The
    # recursive layout check above must run outside this temporary override.
    with patch.multiple(
        bench106,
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
                # A hidden ceiling goes straight to FloorPair. Keep
                # charging both ways into that test to crossings.
                addr = 114 * PAGE + 0x4C83
                target = "c9" if sha256(rom).hexdigest() == PIN else "c7"
                assert rom[addr : addr + 6] == bytes.fromhex(f"6b 26 d8 c3 {target} 41")
                extra = (("floor_test", (115, 0x4C83)),)
                return original(rom, cases, extra_probes=extra)

            with (
                patch.object(stages94, "capture", capture),
                patch.multiple(
                    bench102, BEFORE=BEFORE, PIN=PIN, OUT=folder, VARIANTS=VARIANTS
                ),
            ):
                return bench102.run(task, folder, candidate)
        return bench106.run(task, folder, candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        nargs="?",
        default="compare",
        choices=(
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
