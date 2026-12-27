"""Fuse the terminal projection and fill setup, preserving all surface values."""

from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 114 * PAGE


def sections():
    code, labels = assemble(__file__)
    for key in ("Roof", "Surface", "Stripe", "Phase"):
        start, end = labels[key], labels[key + "End"]
        yield slice(BASE + start, BASE + end), code[start:end]


def apply(data):
    import build124

    reference = build124.TARGET.read_bytes()
    for target, code in sections():
        assert data[target] == reference[target]
        data[target] = code


def verify(rom):
    """Use the v100 guarded chamber, including closed and crossed apertures."""
    import build124
    import verifywall100 as walls

    reference = build124.TARGET.read_bytes()
    previous = bytearray(rom)
    for target, code in sections():
        assert rom[target] == code
        previous[target] = reference[target]
    cases = list(walls.cases())
    flags = rom[BASE + 0x4900 : BASE + 0x4900 + 85]
    original = walls.controlled(checksum(previous), cases, flags, displaced=True)
    candidate = walls.controlled(rom, cases, flags, displaced=True)
    assert original == candidate
    return dict(cases=len(cases), bands=len(cases) * 28, changed=0)
