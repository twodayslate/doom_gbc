"""Link bounded native combat and display variants onto the v108 image."""

from hashlib import sha256
from pathlib import Path
from functools import lru_cache

from bench109 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import build108

DEADLINE, EXTRA = 98, 64
POLL, VIEW = 112, 104
SELECT = "mnclbkst"


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_name("shot109.asm"))


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert set(flags) <= set("mnclbkstx")
    if set(flags) & set("mnclbk"):
        base = 241 * PAGE
        data = bytearray(rom)
        code, lab = native()
        assert rom[base + 0x5F4A : base + 0x5F4D] == bytes.fromhex("c39b5f")
        assert rom[base + 0x4202 : base + 0x420C] == bytes.fromhex(
            "fafd d8fe613018 eab0dd"
        )
        for flag, label, start, limit in (
            ("m", "Motion", 0x5F9B, 0x6085),
            ("n", "Near", 0x5E61, 0x5E9F),
            ("c", "Contact", 0x616D, 0x62A8),
            ("l", "List", 0x6802, 0x6859),
            ("l", "Tail", 0x5F4D, 0x5F9B),
            ("k", "Copy", 0x420C, 0x4221),
            ("b", "Batch", 0x6859, 0x68FB),
        ):
            assert lab[label] == start < lab[label + "End"] <= limit
            if flag in flags:
                end = lab[label + "End"]
                data[base + start : base + end] = code[start:end]
        rom = checksum(data)
    if set(flags) & set("st"):
        import ai109

        rom = ai109.patch(rom, "".join(k for k in "st" if k in flags))
    if "x" in flags:
        data = bytearray(rom)
        addr = 241 * PAGE + 0x5DFE
        assert data[addr : addr + 3] == bytes.fromhex("fa a4 c1")
        data[addr : addr + 3] = bytes.fromhex("cd f1 00")
        rom = checksum(data)
    return rom


def pace(rom, d=DEADLINE, e=EXTRA, *, poll=POLL, view=VIEW):
    assert 0 < d < 144 and 0 <= e <= d
    data = bytearray(rom)
    base = 237 * PAGE
    for pc, old, new in ((0x7773, build108.DEADLINE, d), (0x7781, build108.EXTRA, e)):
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
    keys = dict(
        motion="m",
        near="nc",
        slots="lbk",
        missile="mnclbk",
        actors="st",
        poll="x",
        combined=SELECT,
        both=SELECT,
    )
    out = parts(rom, keys[variant])
    return pace(out) if variant == "both" else out


if __name__ == "__main__":
    rom = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        image = link(rom, trial)
        (OUT / f"{trial}.gbc").write_bytes(image)
        print(trial, sha256(image).hexdigest())
