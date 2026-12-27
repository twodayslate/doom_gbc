"""Replay the v125 camera, gameplay and door tests against v126."""

import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from unittest.mock import patch

import bench124
import bench125
import build125
from bench124 import base, digest, read, save
from build126 import OUT, PIN, TARGET, TRIALS

ROMS = {"before": build125.TARGET, "after": TARGET}
CSV_PIN = "f21f657284462563f6105a4ed1b05603f12813162f81c462314c6f0b99d4708a"
ARCHIVES = {
    "cached": "4ef6587a24b9d934d057faebe18aa7003fb3909309469256c9fb9d5855fe4e27",
    "forced": "8663a85c96984f50ba57bfbfc1bab2705a2ec6a12c80443bfa403019ca670eb4",
    "doors": "3b0d1d655514cd4cdb28db653f68476417478a9be20a464f436ed2cce00f57d4",
}


def reuse():
    """Require the complete measured v125 data set before reusing any captures."""
    src, dst = build125.OUT / "after", OUT / "before"
    if not bench124.existing(src, PIN):
        return False
    files = sorted(src.glob("*.csv"))
    fingerprint = sha256()
    for file in files:
        fingerprint.update((file.name + "\n").encode())
        fingerprint.update(file.read_bytes())
    if fingerprint.hexdigest() != CSV_PIN:
        return False
    images = {src / (key + ".npz"): pin for key, pin in ARCHIVES.items()}
    if any(not f.is_file() or digest(f) != pin for f, pin in images.items()):
        return False
    dst.mkdir(parents=True, exist_ok=True)
    for file in images:
        copyfile(file, dst / file.name)
    for file in files:
        save(dst / file.name, [dict(r, build="before") for r in read(src, file.stem)])
    print("Reused verified v125 captures and timings", PIN, flush=True)
    return True


def run(task, paths=()):
    assert __debug__ and digest(ROMS["before"]) == PIN
    # Keep the previous version's suite, including both renderer checks,
    # moving doors and matched actor frames. Update its printed sheet labels.
    page = base.page
    captions = {
        "Before   /   v124": "Before   /   v125",
        "After   /   v125": "After   /   v126",
    }

    def versioned_page(size, title):
        panel, write = page(size, title)

        def caption(x, y, value, *args, **kwargs):
            write(x, y, captions.get(value, value), *args, **kwargs)

        return panel, caption

    with (
        patch.multiple(
            bench125,
            OUT=OUT,
            PIN=PIN,
            TARGET=TARGET,
            TRIALS=TRIALS,
            ROMS=ROMS,
            reuse=reuse,
        ),
        patch.object(base, "page", versioned_page),
    ):
        bench125.run(task, paths)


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
