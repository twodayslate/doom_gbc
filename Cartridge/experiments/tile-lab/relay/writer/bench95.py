"""Compare the raster cartridge with the tile writer trials.

Run compare for the timing, controls, fixed images, replay and summary.
Use video after compare. Components checks both isolated writer changes.
"""

import argparse
from contextlib import contextmanager
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch

from PIL import ImageDraw

import bench93
import bench94
import check94
import live94
import speed92
import stages94

BEFORE = bench94.OUT / "both.gbc"
OUT = bench94.OUT.parent / "writer"
PIN = "d8b7aa3d0bbf1a52d73484334f8767da57ff29b83255a8eee0c73f3716ade8e3"


class ChartDraw(ImageDraw.ImageDraw):
    """Use the original matched-camera layout with this trial's title."""

    def text(self, xy, text, *args, **kwargs):
        if text == "Hangar  /  Height changes":
            text = "Hangar  /  Tile writer"
        return super().text(xy, text, *args, **kwargs)


@contextmanager
def settings(folder=OUT):
    """Apply the pinned input and redirect all nested reports together."""
    with (
        patch.object(bench94, "BEFORE", BEFORE),
        patch.object(bench94, "OUT", folder),
        patch.object(bench94, "PIN", PIN),
        patch.object(bench93, "ImageDraw", SimpleNamespace(Draw=ChartDraw)),
        bench94.settings(folder),
    ):
        yield


def versions():
    yield "before", BEFORE.read_bytes()
    for name in ("dispatch", "lookup", "both"):
        yield name, (bench93.OUT / f"{name}.gbc").read_bytes()


def run(task, folder=OUT):
    with settings(folder):
        if task == "components":
            with bench93.settings(), patch.object(speed92, "versions", versions):
                speed92.run()
        elif task == "stages":
            stages94.run(folder)
        elif task == "check":
            check94.run(folder / "both.gbc", full=True)
        elif task == "live":
            # live94 uses the old folder bound at import time.
            with patch.object(bench94, "settings", partial(bench94.settings, folder)):
                live94.run()
        else:
            bench94.run(task, folder)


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
