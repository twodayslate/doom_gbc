"""Use the grid wall-slot contract to bypass unneeded flag loads."""

from hashlib import sha256
from compile_relay import PAGE, checksum
from pack102 import BANK, check_sources
from rgb102 import assemble

PIN = "b092323cbe85ff8076687b4e5f94c7112bf113c354452d7edd27b384427b1ab6"


def patch(rom):
    if not __debug__:
        raise RuntimeError("Enable layout checks")
    check_sources(rom)
    assert sha256(rom[BANK * PAGE : (BANK + 1) * PAGE]).hexdigest() == PIN
    base = (BANK - 1) * PAGE
    code, labels = assemble(__file__)
    out = bytearray(rom)
    for label, lo, limit in (
        ("Pack", 0x4100, 0x473B),
        ("Eighth", 0x4B85, 0x4CD8),
        ("PackB", 0x5C00, 0x6000),
        ("PackC", 0x7000, 0x7400),
        ("PackD", 0x7C00, 0x8000),
    ):
        end = labels[label + "End"]
        assert labels[label] == lo < end <= limit
        out[base + lo : base + end] = code[lo:end]
    return checksum(out)


def verify(before, after):
    """Replay the v102 two-bank random panel test against the current pair."""
    from unittest.mock import patch as override
    from build116 import PIN as base_pin
    import bench102
    import pack102

    with (
        override.multiple(bench102, BEFORE=before, PIN=base_pin),
        override.object(pack102, "patch", patch),
    ):
        pack102.verify(after)


def sources(before, after):
    """Check the slot invariant on real grid draws before either packer runs."""
    from collections import Counter
    from struct import unpack
    import expand
    from columns102 import save
    from frame98 import CASES, ROUTES, VIEW_SHARED, camera, measure
    from measure90 import shots

    if not __debug__:
        raise RuntimeError("Enable source checks")
    poses = [s for s in shots()[0] if s.background]
    assert len(poses) == 123
    rows = []
    for build, path in (("before", before), ("after", after)):
        rom = path.read_bytes()
        digest = sha256(rom).hexdigest()
        check_sources(rom)
        for route in ("fixed", *CASES[6:]):
            c = camera(rom)
            gb = c.gb
            m = gb.memory
            counts = Counter(draws=0, slots=0, marked=0, plain=0)

            def capture(_):
                assert m[0xFF70] & 7 in (2, 3)
                pointers = unpack("<20H", bytes(m[0xD480:0xD4A8]))
                first = m[0xD6D4:0xD6E8]
                for x, (ptr, mark) in enumerate(zip(pointers, first, strict=True)):
                    assert mark <= 28
                    if ptr == 0xA700 + 28 * x:
                        bank, key = 3, "marked" if mark < 28 else "plain"
                    else:
                        assert ptr in range(0xB404, 0xBC04, 32) and mark == 28, (
                            build,
                            route,
                            x,
                            hex(ptr),
                            mark,
                        )
                        bank, key = 1, "slots"
                    bands = m[bank, ptr : ptr + 28]
                    assert max(bands[:mark], default=0) < 16 and max(bands) < 64
                    counts[key] += 1
                counts["draws"] += 1

            try:
                if route == "fixed":
                    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(
                        512
                    )
                    gb.hook_register(BANK, 0x4100, capture, None)
                    for s in poses:
                        x, y, yaw = s.camera[:3]
                        c.view(
                            x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened
                        )
                    assert counts["draws"] == 2 * len(poses)
                else:
                    pose, buttons, n = ROUTES[route]
                    c.view(*pose, VIEW_SHARED)
                    gb.hook_register(BANK, 0x4100, capture, None)
                    result = measure(gb, buttons, n)
                    assert not result["overflow"]
                assert counts["slots"] and counts["marked"]
                posts = counts["slots"] + counts["marked"] + counts["plain"]
                assert posts == 20 * counts["draws"]
                rows.append(dict(build=build, route=route, **counts, sha256=digest))
            finally:
                gb.stop(save=False)
    save(after.with_name("pack-sources.csv"), rows)
    print("Packer sources", sum(row["draws"] for row in rows) * 20, "posts")


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    args = cli.parse_args()
    verify(args.before, args.after)
    sources(args.before, args.after)
