"""Compare held inputs at nearby headings across all trial cartridges."""

from unittest.mock import patch

import headings125
from bench126 import OUT, PIN, ROMS, digest, read, save
from build126 import TRIALS


def run():
    assert __debug__ and digest(ROMS["before"]) == PIN
    trials = {name: OUT / f"{name}.gbc" for name in TRIALS}
    routes = read(OUT, "variant-routes")
    for name, path in trials.items():
        sample = [r for r in routes if r["build"] == name]
        assert len(sample) == 12 and {r["sha256"] for r in sample} == {digest(path)}

    def lookup(folder, key):
        assert key == "timing"
        return [r for r in routes if r["build"] == folder.name]

    def store(_, rows):
        assert len(rows) == len(trials) * 21
        save(OUT / "variant-headings.csv", rows)

    with patch.multiple(headings125, OUT=OUT, ROMS=trials, read=lookup, save=store):
        headings125.run()


if __name__ == "__main__":
    run()
