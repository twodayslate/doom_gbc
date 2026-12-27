"""Compare moving projection stages with the same probes as v112."""

from hashlib import sha256
from moving112 import sample, CASES
from columns102 import save
from bench113 import BEFORE, OUT, PIN


def main():
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    rows = []
    for tag, rom in [
        ("before", BEFORE.read_bytes()),
        ("after", (OUT / "both.gbc").read_bytes()),
    ]:
        for route in CASES[6:]:
            r = dict(build=tag, **sample(rom, route), sha256=sha256(rom).hexdigest())
            print(r, flush=True)
            rows.append(r)
    save(OUT / "moving.csv", rows)


if __name__ == "__main__":
    main()
