"""Isolate both floor shortcuts. Every version must draw the same matched frames."""

from hashlib import sha256
from statistics import mean
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import numpy as np

import bench92 as bench
from compare_single import ROUTES
from compile_relay import checksum, PAGE
from measure90 import camera, measure, VIEW_SHARED


def versions():
    selected = bench.ROMS["both"].read_bytes()
    before = bench.BEFORE.read_bytes()
    for name, enable_scan, enable_deck in [
        ("neither", False, False),
        ("scan", True, False),
        ("deck", False, True),
        ("both", True, True),
    ]:
        data = bytearray(selected)
        if not enable_scan:
            bank = 235 * PAGE
            data[bank + 0x606A : bank + 0x61FC] = before[bank + 0x606A : bank + 0x61FC]
        if not enable_deck:
            bank = 115 * PAGE
            data[bank + 0x7400 : bank + 0x7C00] = data[bank + 0x5400 : bank + 0x5C00]
        yield name, checksum(data)


def run():
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    cases = [s for s in bench.grid.shots()[0] if s.background]
    results = []
    reference = None
    with TemporaryDirectory() as tmp, bench.experiment():
        for tag, rom in versions():
            path = Path(tmp) / (tag + ".gbc")
            path.write_bytes(rom)
            with patch.dict(bench.ROMS, {"both": path}):
                frames, _, paths = bench.grid.capture("both", cases, "forced")
            frames = {name: frames[name] for name in paths}
            if reference is None:
                reference = frames
            assert len(frames) == len(reference) == len(cases)
            for k in frames:
                np.testing.assert_array_equal(frames[k], reference[k], err_msg=k)
            speeds = {}
            for name in (
                "offset",
                "curved",
                "reverse",
                "combat-offset",
                "walkway-offset",
                "climb-offset",
            ):
                pose, keys, count = ROUTES[name]
                c = camera(rom)
                try:
                    result = measure(c.view(*pose, VIEW_SHARED), keys, count)
                    assert result["end_mode"] == 1 and not result["overflow"]
                    speeds[name] = result["world_fps"]
                finally:
                    c.gb.stop(save=False)
            row = dict(
                trial=tag,
                identical_views=len(frames),
                mean_fps=round(mean(speeds.values()), 5),
                **speeds,
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            results.append(row)
        bench.grid.save("speed", results)


if __name__ == "__main__":
    run()
