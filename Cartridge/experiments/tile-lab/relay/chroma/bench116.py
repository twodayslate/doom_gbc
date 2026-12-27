"""Check the CPU-only build for exact parity and profile the release ROM."""

from hashlib import sha256
from unittest.mock import patch
import sys

from build116 import BEFORE, OUT, PIN, VARIANTS, link, TIMING
import build115
import bench115
import bench98
from compile_relay import PAGE, checksum


def check_layout(rom):
    old = BEFORE.read_bytes()
    assert sha256(old).hexdigest() == PIN
    assert rom == link(old)
    assert checksum(bytearray(rom)) == rom
    bench115.check_layout(old)
    # The art pass must stay within the resident patterns, material tables
    # and color ramps. No per-frame code or geometry is replaced here.
    import finish116 as art

    v = link(old, "speed")
    off = art.BASE
    end = 0
    for lo, hi in (
        (334, 336),
        (art.load91.OFFSET, art.load91.OFFSET + art.load91.SIZE),
        (off + 0x4600, off + 0x4800),
        (off + 0x4C00, off + 0x5000),
        (off + 0x6400, off + 0x8000),
        (art.LIGHT, art.LIGHT + 24),
        (art.ATLAS + 3840, art.ATLAS + 3880),
    ):
        assert end <= lo and v[end:lo] == rom[end:lo], hex(lo)
        end = hi
    assert v[end:] == rom[end:] and len(v) == 512 * PAGE


def run(task):
    if not __debug__:
        raise RuntimeError("Enable all checks")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    if task == "queuecheck":
        import verifyqueue98
        from trials114 import queue

        with patch.multiple(
            verifyqueue98,
            BEFORE=BEFORE,
            PIN=PIN,
            OUT=OUT,
            check=lambda r, k, new: queue(r, k, *(TIMING if new else build115.TIMING)),
        ):
            return verifyqueue98.run()
    if task in ("check", "releasecheck"):
        import bench97
        import check92
        from bench111 import check_cells
        import check_columns90

        with (
            patch.object(check92, "check_layout", check_layout),
            patch.object(check_columns90, "cells", check_cells),
        ):
            check92.run(OUT / "both.gbc")
        if task == "releasecheck":
            return
        with (
            patch.multiple(bench98, BEFORE=BEFORE, PIN=PIN, check_layout=check_cpu),
            patch.object(bench97, "check_cells", check_cells),
        ):
            return bench98.run("check", OUT / "cpu")
    if task == "resume":
        from verifyresume106 import run as resume
        from columns102 import save

        after = (OUT / "both.gbc").read_bytes()
        check_layout(after)
        rows = [
            dict(build=name, **r, sha256=sha256(rom).hexdigest())
            for name, rom in [("before", BEFORE.read_bytes()), ("after", after)]
            for r in resume(rom)
        ]
        return save(OUT / "resume.csv", rows)
    if task in ("scores", "summary", "replay"):
        import views116

        return views116.run(task)
    # Tests requiring the old tile number or palette for every pixel use
    # the same CPU and schedule as the release with v115 art installed.
    cpu = task in (
        "parity",
        "live",
        "writercheck",
        "shorecheck",
        "crossings",
        "flightcheck",
        "wallcheck",
    )
    folder = OUT / "cpu" if cpu else OUT
    if cpu:
        check_cpu((folder / "both.gbc").read_bytes())
    with patch.multiple(
        bench115,
        BEFORE=BEFORE,
        PIN=PIN,
        OUT=folder,
        VARIANTS=VARIANTS[:-1] if task == "components" else VARIANTS,
    ):
        return bench115.run("scores" if task == "parity" else task, folder)


def check_cpu(rom):
    assert rom == link(BEFORE.read_bytes(), "speed")
    bench115.check_layout(BEFORE.read_bytes())


if __name__ == "__main__":
    run(sys.argv[1])
