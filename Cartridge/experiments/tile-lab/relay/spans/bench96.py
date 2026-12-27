"""Compare the tile writer cartridge with the floor and wall span trials.

Run compare to collect gameplay, fixed cameras and replay before video.
Use components to measure floor and wall changes separately.
"""

import argparse
from contextlib import contextmanager
from unittest.mock import patch

import bench95

BEFORE = bench95.OUT / "both.gbc"
OUT = bench95.OUT.parent / "spans"
PIN = "09f243920ea7fe97708061256598d4bbb624567ee33146fe862d5427f8803c40"


class ChartDraw(bench95.ChartDraw):
    """Keep the matched-camera chart layout and identify this experiment."""

    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Surface spans"
        return super().text(xy, text, *args, **kwargs)


def versions():
    yield "before", BEFORE.read_bytes()
    for name in ("floor", "wall", "both"):
        yield name, (bench95.OUT / f"{name}.gbc").read_bytes()


@contextmanager
def settings(folder=OUT):
    """Apply the pinned baseline and redirect even the nested v93 reports."""
    with (
        patch.object(bench95, "BEFORE", BEFORE),
        patch.object(bench95, "PIN", PIN),
        patch.object(bench95, "OUT", folder),
        patch.object(bench95, "ChartDraw", ChartDraw),
        patch.object(bench95, "versions", versions),
        bench95.settings(folder),
    ):
        yield


def run(task, folder=OUT):
    with settings(folder):
        bench95.run(task, folder)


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
            "check",
            "live",
        ),
    )
    run(parser.parse_args().task)
