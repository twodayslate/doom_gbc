"""Benchmark the v97 ray cartridge and the frame-time trials.

Run compare before video. Use components to time each isolated change.
All reports use the same ROM pair, including the nested gameplay probes.
"""

import argparse
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import bench96
import bench97
import check92
import check_columns90 as columns
from compile_relay import PAGE, checksum
import verify96
import verify97

BEFORE = bench97.OUT / "both.gbc"
OUT = bench97.OUT.parent / "frames"
PIN = "19607265fd1909bfa40be164314ec787bb15fabe1bdabd3d35cc99add0048d5e"
VARIANTS = ("clip", "sim", "pacing", "both")


# Half-open CPU address ranges in the game loop in ROM bank 238.
LOOP_EDITS = (
    (0x585C, 0x58AC),
    (0x75CF, 0x75D2),
    (0x7770, 0x7786),
)


class ChartDraw(bench97.ChartDraw):
    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Frame timing"
        return super().text(xy, text, *args, **kwargs)


def versions():
    yield "before", BEFORE.read_bytes()
    for name in VARIANTS:
        yield name, (bench96.OUT / f"{name}.gbc").read_bytes()


@contextmanager
def settings(folder=OUT):
    # Leave the v97 constants intact for its linker and ray model.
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
    """Require the exact link and preserve the v92 layout checks."""
    from build98 import link

    previous = BEFORE.read_bytes()
    assert sha256(previous).hexdigest() == PIN
    assert rom == link(previous), "cartridge does not match a fresh link"
    assert checksum(bytearray(rom)) == rom
    # Bank 20's ray kernel already changed at v97. Require its exact
    # bytes before normalizing that range for the v92 static guard.
    ray = slice(20 * PAGE, 20 * PAGE + 0x400)
    assert rom[ray] == previous[ray]
    legacy = bytearray(rom)
    legacy[ray] = check92.PREVIOUS.read_bytes()[ray]
    # Only normalize linked game loop instructions for v92's static check.
    # All CPU, map upload and display probes see the untouched candidate.
    base = (238 - 1) * PAGE
    for lo, hi in LOOP_EDITS:
        assert 0x4000 <= lo < hi <= 0x8000
        legacy[base + lo : base + hi] = previous[base + lo : base + hi]
    original(checksum(legacy))


def records(path):
    # verify97 infers slot width by comparing the Save routine to v96.
    # Keep that reference for the mathematical model, while capturing
    # both actual cartridges and reporting their own hashes and ray counts.
    model = bench97.BEFORE.read_bytes()
    assert sha256(model).hexdigest() == bench97.PIN
    capture = verify97.capture

    def project(rom, previous):
        streams = slice(20 * PAGE + 0x800, 111 * PAGE)
        assert model[streams] == previous[streams] == rom[streams]
        return capture(rom, model)

    with (
        patch.object(verify97, "BEFORE", BEFORE),
        patch.object(verify97, "PIN", PIN),
        patch.object(verify97, "capture", project),
    ):
        verify97.run(path)


def run(task, folder=OUT):
    with settings(folder):
        if task == "records":
            records(folder / "both.gbc")
        elif task == "verify":
            with (
                patch.object(verify96, "BEFORE", BEFORE),
                patch.object(verify96, "PIN", PIN),
                patch.object(verify96, "OUT", folder),
                patch.object(
                    verify96, "capture", lru_cache(maxsize=2)(verify96.capture)
                ),
            ):
                for tag in VARIANTS:
                    verify96.run(folder / f"{tag}.gbc")
        elif task == "check":
            with (
                patch.object(check92, "check_layout", check_layout),
                patch.object(columns, "cells", bench97.check_cells),
            ):
                bench96.run(task, folder)
        else:
            bench96.run("components" if task == "speed" else task, folder)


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
        records(args.candidate)
    else:
        parser.error("Only records accepts a candidate path")
