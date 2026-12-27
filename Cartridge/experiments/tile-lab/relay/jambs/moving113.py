"""Compare moving projection stages with the same probes as v112."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from moving112 import sample, CASES
from columns102 import save
from bench113 import BEFORE, OUT, PIN
from build113 import SELECT, parts


def trace(flags):
    rom = parts(BEFORE.read_bytes(), flags)
    digest = sha256(rom).hexdigest()
    if flags == SELECT:
        assert rom == (OUT / "both.gbc").read_bytes()
    return [
        dict(build=flags or "before", **sample(rom, route), sha256=digest)
        for route in CASES[6:]
    ]


def main():
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    with ProcessPoolExecutor(5) as pool:
        groups = list(pool.map(trace, ("", "fsx", "csx", "bcsx", SELECT)))
    save(OUT / "moving-trials.csv", [r for group in groups for r in group])
    save(
        OUT / "moving.csv", groups[0] + [dict(row, build="after") for row in groups[-1]]
    )


if __name__ == "__main__":
    main()
