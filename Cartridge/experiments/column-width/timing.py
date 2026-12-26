"""Compare visible updates at emulated speed. Run from Cartridge.

Use the continuous harness PYTHONPATH and DENSE=1. Pass Glide, Width40,
Width80 or Width160 for a single build, or no argument for all four.
Each scene runs without hooks first, then with cache counters separately.
"""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import numpy as np
from benchmarks import EXTRA, headroom, measure, rom, write_rows
from motion import track
from sample_walks import WALKS

WIDTHS = {"Glide": 20, "Width40": 40, "Width80": 80, "Width160": 160}
TRIALS = (
    "turn",
    "forward",
    "fight",
    "attack",
    "replay",
    "stairs",
    "climb",
    "door",
    "computer",
    "crossing",
    "ledge",
    "corridor",
    "bend",
)
# These are the same six sustained walks used by continuous/summary.csv.
# The prior sector 67 fixture runs into geometry before the walk completes.
CONTROLS = {
    k: v for k, v in WALKS.items() if k.startswith("control-") and k != "control-67"
}
HISTORY = Path(__file__).resolve().parents[1] / "continuous"


def trial(name, key):
    # measure.run reads the initial background and then each published page.
    # Observe its existing decoder to also count larger changes on the same run.
    decode = measure.bg
    anchor = None
    changes = 0

    def observe(gb):
        nonlocal anchor, changes
        data = decode(gb)
        pixels = np.frombuffer(data, dtype=np.uint8)
        assert pixels.size == 160 * 112
        if anchor is None:
            anchor = pixels
        elif 100 * np.count_nonzero(pixels != anchor) >= pixels.size:
            anchor = pixels
            changes += 1
        return data

    with patch.object(measure, "bg", observe):
        row = measure.run((name, key, False))
    row["substantial_fps"] = round(changes * measure.HZ / row["ticks"], 2)
    row.update(measure.run((name, key, True)))
    assert row["ticks"] == measure.trials[key][-1] and row["overflow"] == 0
    assert row["substantial_fps"] <= row["background"] <= row["pages"]
    assert 0 <= row["hits"] <= row["draws"] and row["draws"] > 0
    return row


def check_control(rows):
    """Fail loudly if the reference cartridge or the measurement setup drifted."""
    with (HISTORY / "times.csv").open() as f:
        for old in csv.DictReader(f):
            if old["tag"] == "Glide":
                new = rows[old["test"]]
                assert all(str(new[k]) == v for k, v in old.items()), (old, new)
    with (HISTORY / "all-changes.csv").open() as f:
        for old in csv.DictReader(f):
            if old["name"] == "Glide" and old["test"] in CONTROLS:
                new = rows[old["test"]]
                assert new["background"] == float(old["scene_fps"])
                assert new["substantial_fps"] == float(old["substantial_fps"])
                assert new["hold_ms"] == int(old["max_hold_ms"])


def benchmark(name):
    data = rom(name)

    def init(tag, key):
        gb, inputs = headroom.init("fast", key, data)
        if gb.memory[0xC2FF] != 5:
            gb.stop(save=False)
            raise AssertionError((tag, key, "expected mode 5"))
        return gb, inputs

    with (
        patch.dict(measure.trials, {**EXTRA, **CONTROLS}),
        patch.object(measure, "init", init),
    ):
        rows = {key: trial(name, key) for key in (*TRIALS, *CONTROLS)}
        motion = track(name, "replay")
    if name == "Glide":
        check_control(rows)
    assert len(TRIALS) == 13 and len(CONTROLS) == 6
    assert all(rows[k]["ticks"] == 80 for k in CONTROLS)
    # Average the six equal-duration walks separately. Avoid pooling them
    # with the longer mixed replay or the shorter combat tests.
    summary = dict(
        tag=name,
        columns=WIDTHS[name],
        **{k: rows[k]["background"] for k in TRIALS},
        replay_input_fps=motion["input_rate"],
        replay_moving_hold_ms=motion["moving_gap_ms"],
        walks_fps=round(mean(rows[k]["background"] for k in CONTROLS), 2),
        walks_substantial_fps=round(
            mean(rows[k]["substantial_fps"] for k in CONTROLS), 2
        ),
        walks_hold_ms=max(rows[k]["hold_ms"] for k in CONTROLS),
        trial_hits=sum(rows[k]["hits"] for k in TRIALS),
        trial_draws=sum(rows[k]["draws"] for k in TRIALS),
        walk_hits=sum(rows[k]["hits"] for k in CONTROLS),
        walk_draws=sum(rows[k]["draws"] for k in CONTROLS),
        rom_sha256=sha256(data).hexdigest(),
    )
    return rows.values(), summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builds", nargs="*", help=", ".join(WIDTHS))
    parser.add_argument("--out", type=Path, default=Path("build/column-width"))
    args = parser.parse_args()
    names = args.builds or list(WIDTHS)
    if len(set(names)) != len(names) or set(names) - WIDTHS.keys():
        parser.error("specify each build at most once from " + ", ".join(WIDTHS))
    results, summaries = [], []
    for name in names:
        rows, summary = benchmark(name)
        results.extend(rows)
        summaries.append(summary)
        print(summary, flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    write_rows(args.out / "timing.csv", results)
    write_rows(args.out / "fps.csv", summaries)


if __name__ == "__main__":
    main()
