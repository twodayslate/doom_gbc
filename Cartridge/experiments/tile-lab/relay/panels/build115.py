"""Link movement and tile optimizations against the pinned v114 cartridge."""

from hashlib import sha256
from functools import lru_cache
from pathlib import Path
import diagonal115
import build114
from build114 import OUT as PREVIOUS
from compile_relay import PAGE, checksum
from rgb102 import assemble

BEFORE = PREVIOUS / "both.gbc"
OUT = PREVIOUS.parent / "panels"
PIN = "3e183381cc21cd12cf87919f7a7c854c963f0495f5c0c4e17e3659fff3549d5f"
VARIANTS = ("diagonal", "rows", "map", "both")
SELECT = "rdms"
TIMING = ("wrgsc", 112, 94, 110, 108, 105, 120)


@lru_cache(None)
def native(name):
    return assemble(Path(__file__).with_name(name + "115.asm"))


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Enable link assertions")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    assert set(flags) <= set("rdms") and ("m" not in flags or "r" in flags)
    if "d" in flags:
        rom = diagonal115.patch(rom)
    data = bytearray(rom)
    code, lab = native("refill")
    for flag, label, lo, hi in [
        ("r", "Rows", 0x73D8, 0x7500),
        ("m", "Source", 0x6BEF, 0x6C01),
        ("m", "Install", 0x72E9, 0x730F),
        ("m", "Copy", 0x7500, 0x7589),
    ]:
        end = lab["KernelEnd" if label == "Copy" else label + "End"]
        assert lab[label] == lo < end <= hi
        if flag in flags:
            data[lo:end] = code[lo:end]
    if "s" in flags:
        code, lab = native("strips")
        b = 235 * PAGE
        for label, lo, hi in [
            ("Dry", 0x6115, 0x614F),
            ("Wet", 0x6155, 0x619B),
            ("LastDry", 0x61C3, 0x61EE),
        ]:
            end = lab[label + "End"]
            assert lab[label] == lo < end <= hi
            data[b + lo : b + end] = code[lo:end]
    return checksum(data)


def pace(rom, spec):
    data = bytearray(rom)
    flags, d, e, p, v, a, i = spec
    assert (
        flags == "wrgsc"
        and 0 < e <= d < 144
        and 0 < min(p, v, a, i) <= max(p, v, a, i) < 144
    )
    _, od, oe, op, ov, oa, oi = build114.SELECT
    for bank, pc, old, new in [
        (238, 0x7773, od, d),
        (238, 0x7781, oe, e),
        (238, 0x7FE7, ov, v),
        (0, 0xF4, op, p),
        (0, 0xF6, 144 - op, 144 - p),
        (0, 0x160C, oi, i),
        (0, 0x160E, 147 - oi, 147 - i),
        (247, build114.native()[1]["ActorLine"] + 1, oa, a),
    ]:
        at = max(bank - 1, 0) * PAGE + pc
        assert data[at] == old
        data[at] = new
    return checksum(data)


def link(rom, variant="both"):
    result = parts(rom, dict(diagonal="d", rows="r", map="rm", both=SELECT)[variant])
    return pace(result, TIMING) if variant == "both" else result


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for v in VARIANTS:
        result = link(BEFORE.read_bytes(), v)
        (OUT / (v + ".gbc")).write_bytes(result)
        print(v, sha256(result).hexdigest())
