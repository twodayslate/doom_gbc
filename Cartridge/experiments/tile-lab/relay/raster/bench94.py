"""Compare the previous posts cartridge with the raster changes.

The default compare command measures time, controls, scores and replay and
then builds the summary. Run video afterwards for the two gameplay clips.
Use components for the stream and wall experiments, headings for the angle
sweep and profile for CPU stage and column timings.
"""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from statistics import mean
from unittest.mock import patch

import bench93
from compare_single import ROUTES
from measure90 import VIEW_SHARED, camera, measure
import profile93
import speed92

BEFORE = bench93.ROMS["after"]
OUT = BEFORE.parent.parent / "raster"
PIN = "a4c73086cd9a09fee4c66a65b5d7c01a7975eeab947d320ea7e8ded46e776ad7"


@contextmanager
def settings(folder=OUT):
    """Redirect both v93 inputs and all nested reports to this trial."""
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN, BEFORE
    assert folder.resolve() != BEFORE.parent.resolve()
    roms = {"before": BEFORE, "after": folder / "both.gbc"}
    with (
        patch.object(bench93, "BEFORE", BEFORE),
        patch.object(bench93, "ROMS", roms),
        patch.object(bench93, "OUT", folder),
    ):
        yield


def components():
    def versions():
        yield "before", BEFORE.read_bytes()
        for name in ("stream", "walls", "both"):
            yield name, (bench93.OUT / f"{name}.gbc").read_bytes()

    with bench93.settings(), patch.object(speed92, "versions", versions):
        speed92.run()


def headings():
    """Apply the v93 angle sweep to just the two cartridges in this trial."""
    rows = []
    with bench93.experiment():
        for label, path in bench93.ROMS.items():
            rom = path.read_bytes()
            for route in ("climb-offset", "walkway-offset", "combat-offset"):
                (x, y, yaw), buttons, n = ROUTES[route]
                speeds = []
                for delta in (-4, -2, -1, 0, 1, 2, 4):
                    heading = (yaw + delta) % 256
                    c = camera(rom)
                    try:
                        result = measure(c.view(x, y, heading, VIEW_SHARED), buttons, n)
                    finally:
                        c.gb.stop(save=False)
                    assert result["end_mode"] == 1 and not result["overflow"]
                    assert result["frames"] == n
                    rows.append(
                        dict(
                            build=label,
                            route=route,
                            delta=delta,
                            heading=heading,
                            **result,
                        )
                    )
                    speeds.append(result["world_fps"])
                print(label, route, round(mean(speeds), 3), flush=True)
        bench93.grid.save("headings", rows)


def run(task, folder=OUT):
    with settings(folder):
        if task == "profile":
            profile93.run()
        elif task == "components":
            components()
        elif task == "headings":
            headings()
        elif task == "compare":
            bench93.run([])
        elif task == "video":
            bench93.run(["motion", "video"])
        else:
            bench93.run([task])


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
        ),
    )
    run(parser.parse_args().task)
