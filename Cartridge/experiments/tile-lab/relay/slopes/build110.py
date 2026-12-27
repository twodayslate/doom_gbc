"""Link native projection variants over the v109 cartridge."""

from hashlib import sha256
from pathlib import Path
from functools import lru_cache
from bench110 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import build109
import ray110
import terminal110

DEADLINE, EXTRA, POLL, VIEW = 104, 76, 111, 104
SELECT = "rdtuwbh"


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_name("slopes110.asm"))


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert set(flags) <= set("rdtuwbhp")
    data = bytearray(rom)
    base = 114 * PAGE
    # The old portal continuation jumps to Publish. The unused tail
    # now holds the shortened brush for wet risers.
    assert rom[base + 0x412A : base + 0x412D] == bytes.fromhex("c3 6e 44")
    code, lab = native()
    for flag, key, lo, hi in (
        ("p", "Bands", 0x5525, 0x5564),
        ("p", "Ramp", 0x4D45, 0x4D6E),
        ("b", "Drop", 0x4000, 0x407D),
        ("b", "Rise", 0x4C9C, 0x4D00),
        ("b", "Bounds", 0x4687, 0x4691),
        ("w", "Wet", 0x46AE, 0x46C5),
        ("w", "WetSpan", 0x4250, 0x4263),
        ("w", "WetFill", 0x412D, 0x414E),
        ("h", "Lower", 0x4C60, 0x4C90),
    ):
        end = lab[key + "End"]
        assert lo == lab[key] < end <= hi
        if flag in flags:
            data[base + lo : base + end] = code[lo:end]
    rom = checksum(data)
    if "r" in flags:
        rom = ray110.patch(rom)
    wall = "".join(c for c in "dtu" if c in flags)
    if wall:
        rom = terminal110.patch(rom, wall)
    return rom


def pace(rom, d=DEADLINE, e=EXTRA, *, poll=POLL, view=VIEW):
    assert 0 < d < 144 and 0 <= e <= d
    data = bytearray(rom)
    base = 237 * PAGE
    for pc, old, new in ((0x7773, build109.DEADLINE, d), (0x7781, build109.EXTRA, e)):
        assert data[base + pc] == old
        data[base + pc] = new
    assert 0 < poll < 144 and 0 < view < 144
    assert data[0xF1:0xF8] == bytes.fromhex("f044d670fe20dc")
    assert data[base + 0x7FE4 : base + 0x7FE9] == bytes.fromhex("f044fe68d8")
    data[0xF4], data[0xF6] = poll, 144 - poll
    data[base + 0x7FE7] = view
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    flags = dict(ray="r", wall="dtu", floor="wbh", combined=SELECT, both=SELECT)
    out = parts(rom, flags[variant])
    return pace(out) if variant == "both" else out


if __name__ == "__main__":
    rom = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        image = link(rom, trial)
        (OUT / f"{trial}.gbc").write_bytes(image)
        print(trial, sha256(image).hexdigest())
