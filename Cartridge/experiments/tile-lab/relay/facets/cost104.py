"""Measure completed wall draws between the terminal reader and Publish.

Use the same measured routes as the frame profiler. cost100.profile checks
each hooked run against uninstrumented gameplay. Durations include interrupts.
"""

from hashlib import sha256
from pathlib import Path
from bench104 import BEFORE, OUT, PIN
from columns102 import save
from cost100 import profile
from frame98 import CASES
from rgb102 import assemble
from build104 import link


def probes(new):
    labels = assemble(Path(__file__).with_name("walls104.asm"))[1]
    # Retain the shared v100 cache and v103 projection entry addresses.
    # The v104 terminal pair moves into the gap immediately after the seeds.
    return {
        0x426F: "begin",
        0x42FC: "orientation",
        0x4350: "eligibility",
        0x4364: "cache_probe",
        0x439F: "cache_hit",
        0x43B6: "cache_install",
        0x43CD: "cache_conflict",
        0x43E7: "ceiling",
        0x487B: "paint_top",
        (labels["Aperture.floor"] if new else 0x4DB3): "floor",
        0x480F: "paint_bottom",
        0x4D00: "clip",
        (labels["Tail"] if new else 0x4D16): "pair",
        (labels["Finish.plain"] if new else 0x4D1C): "plain",
        0x4405: "trim",
        0x446E: "end",
    }


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    old = BEFORE.read_bytes()
    new = (OUT / "both.gbc").read_bytes()
    assert sha256(old).hexdigest() == PIN and new == link(old)
    rows = []
    for name, rom in (("before", old), ("after", new)):
        sites = probes(name == "after")
        digest = sha256(rom).hexdigest()
        for route in CASES[6:]:
            rows.extend(
                dict(build=name, **row, sha256=digest)
                for row in profile(rom, route, sites)
            )
    save(OUT / "wall-costs.csv", rows)


if __name__ == "__main__":
    main()
