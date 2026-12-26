"""Native LCD output under matching commands, in real time."""

from motion_video import run
from movie import record
from precompute import OUT, save
from timing import path


def compare(tag):
    versions = (("before", "Live 20"), (tag, "160 on cache hits"))
    for name, _ in versions:
        rows = []
        for route, keys in [
            ("walk", ["up"]),
            ("stairs", ["up"]),
            ("zigzag", ["right"]),
            ("fight", ["right", "a"]),
        ]:
            _, fps = record(
                name, "climb" if route == "stairs" else route, keys, 300, rom=path(name)
            )
            rows.append(dict(route=route, fps=fps))
        save(name + "-motion", rows)
    run(
        versions,
        "Same controls in PyBoy    /    Independent game runs    /    All 300 refreshes per scene",
        OUT,
        path,
    )


if __name__ == "__main__":
    import sys

    compare(sys.argv[1] if len(sys.argv) > 1 else "dense160")
