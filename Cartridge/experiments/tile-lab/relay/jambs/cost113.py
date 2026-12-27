"""Split terminal wall cycles at common instruction boundaries."""

from cost100 import profile, CASES
from bench113 import OUT, BEFORE
from hashlib import sha256
from columns102 import save

STAGES = {
    0x426F: "begin",
    0x42FE: "orientation",
    0x4350: "eligibility",
    0x4364: "cache_probe",
    0x439F: "cache_hit",
    0x43B6: "cache_install",
    0x43CD: "cache_conflict",
    0x43E7: "prepare",
    0x487B: "ceiling",
    0x4DB3: "floor_test",
    0x4DD1: "floor",
    0x4D00: "setup",
    0x496A: "pair",
    0x4D16: "plain",
    0x4405: "trim",
    0x446E: "end",
}


def main():
    rows = []
    for build, path in (("before", BEFORE), ("after", OUT / "both.gbc")):
        rom = path.read_bytes()
        digest = sha256(rom).hexdigest()
        for route in CASES[6:]:
            for row in profile(rom, route, STAGES):
                rows.append(dict(build=build, **row, sha256=digest))
    save(OUT / "wall-times.csv", rows)


if __name__ == "__main__":
    main()
