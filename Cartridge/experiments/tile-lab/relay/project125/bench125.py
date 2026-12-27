"""Measure v125 projection against v124 on identical camera and input suites."""

import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import bench124
import build124
from bench124 import base, bench121, digest, read, save
from build125 import OUT, PIN, TARGET, TRIALS

ROMS = {"before": build124.TARGET, "after": TARGET}
ARCHIVES = {
    "cached": "4ef6587a24b9d934d057faebe18aa7003fb3909309469256c9fb9d5855fe4e27",
    "forced": "8663a85c96984f50ba57bfbfc1bab2705a2ec6a12c80443bfa403019ca670eb4",
    "doors": "c7d7736770327a2167eb3214c7e659c1bf5839cb53d7560f2cc3d6f8c2cac791",
}
CSV_PIN = "1528aa66b1a276f63f074c0188a73e7ad70612d88c7d4268cf6c0de298c4552e"


def reuse():
    """Only accept the complete, byte-identical v124 capture set."""
    src, dst = build124.OUT / "after", OUT / "before"
    if not bench124.existing(src, PIN):
        return False
    files = sorted(src.glob("*.csv"))
    checksum = sha256()
    for file in files:
        checksum.update((file.name + "\n").encode())
        checksum.update(file.read_bytes())
    if checksum.hexdigest() != CSV_PIN:
        return False
    for key, pin in ARCHIVES.items():
        file = src / (key + ".npz")
        if not file.is_file() or digest(file) != pin:
            return False
    dst.mkdir(parents=True, exist_ok=True)
    for key in ARCHIVES:
        name = key + ".npz"
        copyfile(src / name, dst / name)
    for file in files:
        save(
            dst / file.name, [dict(row, build="before") for row in read(src, file.stem)]
        )
    print("Reused verified v124 captures and timings", PIN, flush=True)
    return True


def door_trials(paths):
    """Measure both sides of the four doors with actors enabled and isolated."""
    trials = {p.stem: p for p in paths if p not in ROMS.values()}
    assert not trials.keys() & ROMS.keys()
    records = []
    with patch.multiple(bench121, OUT=OUT, ROMS={**ROMS, **trials}):
        for tag in ("before", *trials, "after"):
            rom = bench121.ROMS[tag]
            pin = digest(rom)
            if tag in trials:
                bench121.doors(tag)
            rows = read(OUT / tag, "approaches")
            assert len(rows) == 16 and all(r["sha256"] == pin for r in rows)
            records.extend(dict(row, build=rom.stem) for row in rows)
    save(OUT / "variant-approaches.csv", records)


def run(task, paths=()):
    assert __debug__ and digest(ROMS["before"]) == PIN
    if task == "door-trials":
        return door_trials(paths or [OUT / (label + ".gbc") for label in TRIALS])

    # Keep v124's plotting and scoring code. Change only the two fixed
    # cartridge labels and the heading on the projection comparison.
    page = base.page
    captions = {
        "Before   /   v123": "Before   /   v124",
        "After   /   v124": "After   /   v125",
    }

    def versioned_page(size, title):
        if title == "Projection and tiles":
            title = "Dynamic projection"
        panel, write = page(size, title)

        def caption(x, y, value, *args, **kwargs):
            write(x, y, captions.get(value, value), *args, **kwargs)

        return panel, caption

    with (
        patch.multiple(
            bench124,
            OUT=OUT,
            PIN=PIN,
            ROMS=ROMS,
            TARGET=TARGET,
            TRIALS=TRIALS,
            reuse=reuse,
        ),
        patch.object(base, "page", versioned_page),
    ):
        bench124.run(task, paths)
        if task in ("report", "all"):
            lifts = read(OUT, "matched-lifts")
            assert lifts and not any(int(r["changed_pixels"]) for r in lifts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=(
            "all",
            "before",
            "force-before",
            "after",
            "scores",
            "time",
            "motion",
            "walk",
            "report",
            "budget",
            "variants",
            "door-trials",
        ),
    )
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    if args.paths and args.task not in ("variants", "door-trials"):
        parser.error("Explicit ROM paths apply only to variants and door-trials")
    run(args.task, args.paths)
