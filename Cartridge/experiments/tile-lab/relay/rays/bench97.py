"""Compare the span cartridge with the ray projection trials.

Run compare to collect gameplay, fixed cameras and replay before video.
Use components to measure kernel and traversal changes separately.
"""

import argparse
from contextlib import contextmanager
from functools import lru_cache
from unittest.mock import patch

import bench96
import check92
import check_columns90 as columns
from compile_relay import PAGE, checksum
import verify96

BEFORE = bench96.OUT / "both.gbc"
OUT = bench96.OUT.parent / "rays"
PIN = "7ae9727a1abe61cff370f40684ccc41925f8fb25ee2420ca64812adca704c08b"
VARIANTS = ("kernel", "traverse", "turns", "both")


class ChartDraw(bench96.ChartDraw):
    """Keep the matched-camera chart layout and identify this experiment."""

    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Ray projection"
        return super().text(xy, text, *args, **kwargs)


def versions():
    yield "before", BEFORE.read_bytes()
    for name in VARIANTS:
        yield name, (bench96.OUT / f"{name}.gbc").read_bytes()


@contextmanager
def settings(folder=OUT):
    """Apply the pinned baseline and redirect even the nested v93 reports."""
    with (
        patch.object(bench96, "BEFORE", BEFORE),
        patch.object(bench96, "PIN", PIN),
        patch.object(bench96, "OUT", folder),
        patch.object(bench96, "ChartDraw", ChartDraw),
        patch.object(bench96, "versions", versions),
        bench96.settings(folder),
    ):
        yield


def check_layout(rom, original=check92.check_layout):
    """Keep v92's layout guards and check the replacement code against a fresh link."""
    from build97 import link

    previous = BEFORE.read_bytes()
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    legacy = bytearray(rom)
    # v92 compared all of bank 20, including the ray kernel. Only restore
    # $4000–$43ff for that static guard. All CPU probes run on the actual ROM.
    start = 20 * PAGE
    legacy[start : start + 0x400] = previous[start : start + 0x400]
    original(checksum(legacy))


def check_cells(images, original=columns.cells):
    """Compare the full dispatcher against the grid with the new copy length."""
    from build97 import assembly

    _, labels = assembly()
    ref = bytearray(images["grid"])
    length = 20 * PAGE + 0x5A
    assert ref[length] == 177
    ref[length] = labels["KernelEnd"] - labels["Kernel"]
    original({**images, "grid": checksum(ref)})


def run(task, folder=OUT):
    with settings(folder):
        if task == "verify":
            with (
                patch.object(verify96, "BEFORE", BEFORE),
                patch.object(verify96, "PIN", PIN),
                patch.object(verify96, "OUT", folder),
                # Keep the identical v96 captures across component comparisons.
                patch.object(
                    verify96, "capture", lru_cache(maxsize=2)(verify96.capture)
                ),
            ):
                for tag in VARIANTS:
                    verify96.run(
                        folder / f"{tag}.gbc", allow_more_hits=tag in ("turns", "both")
                    )
        elif task == "check":
            with (
                patch.object(check92, "check_layout", check_layout),
                patch.object(columns, "cells", check_cells),
            ):
                bench96.run(task, folder)
        else:
            bench96.run(task, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        nargs="?",
        default="compare",
        choices=(
            "compare",
            "time",
            "controls",
            "scores",
            "replay",
            "summary",
            "video",
            "components",
            "headings",
            "profile",
            "stages",
            "verify",
            "check",
            "live",
        ),
    )
    run(parser.parse_args().task)
