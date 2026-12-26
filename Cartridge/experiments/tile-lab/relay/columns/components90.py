"""Time individual projection and writer changes with the same gameplay inputs."""

from hashlib import sha256
from statistics import mean
from compare_single import ROUTES
from compare_grid90 import save
from compare_columns90 import ROMS, experiment
from measure90 import camera, VIEW_SHARED, measure
from build_columns90 import widen
from fast20 import optimize


def variants(src):
    yield "before", src
    yield "fetch", optimize(src, writer=False)
    yield "writer", optimize(src, projection=False)
    fast = optimize(src)
    for width in (20, 40, 80, 160):
        yield f"w{width}-original-vertical", widen(fast, width, direct=False)
        data = widen(fast, width)
        assert data == ROMS[f"w{width}"].read_bytes()
        yield f"w{width}", data


def run():
    rows = []
    with experiment():
        for tag, rom in variants(ROMS["grid"].read_bytes()):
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
                mean_fps=round(mean(speeds.values()), 5),
                **speeds,
                sha256=sha256(rom).hexdigest(),
            )
            rows.append(row)
            print(tag, row["mean_fps"], flush=True)
        save("components", rows)


if __name__ == "__main__":
    run()
