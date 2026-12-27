"""Assemble and link the native sky, shore and tile writer trials."""

from hashlib import sha256
from pathlib import Path
from functools import lru_cache

from bench108 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import writer108
import build107

DEADLINE, EXTRA = 98, 74
POLL, VIEW = 112, 104
SELECT = "sew"


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_name("shore108.asm"))


def relief(rom, flags):
    data = bytearray(rom)
    b = 235 * PAGE
    code, labels = native()
    lut = rom[b + 0x5CCB : b + 0x5DCB]
    assert all(lut[i << 6] == 144 for i in range(4))
    assert lut[191] == lut[255] == 147
    assert labels["Sky"] == 0x602F and labels["Found"] == 0x60BF
    assert labels["Restore"] >= 0x61EE
    assert all(
        0x59CB + 192 * p + 32 * y + 19 < 0x5CCB
        and (0xCB + 192 * p + 32 * y) % 256 + 20 <= 255
        for p in range(4)
        for y in range(6)
    )
    for name, key in (("Sky", "s"), ("Restore", "s"), ("Found", "e")):
        if key in flags:
            low, high = labels[name], labels[name + "End"]
            data[b + low : b + high] = code[low:high]
    return checksum(data)


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert set(flags) <= set("sew")
    if "s" in flags or "e" in flags:
        rom = relief(rom, flags)
    if "w" in flags:
        rom = writer108.patch(rom)
    return rom


def pace(rom, d=DEADLINE, e=EXTRA, *, poll=POLL, view=VIEW):
    assert 0 < d < 144 and 0 <= e <= d
    data = bytearray(rom)
    base = 237 * PAGE
    for pc, old, new in ((0x7773, build107.DEADLINE, d), (0x7781, build107.EXTRA, e)):
        assert data[base + pc] == old
        data[base + pc] = new
    assert 0 < poll < 144 and 0 < view < 144
    assert data[0xF1:0xF8] == bytes.fromhex("f044d672fe1edc")
    assert data[base + 0x7FE4 : base + 0x7FE9] == bytes.fromhex("f044fe68d8")
    data[0xF4], data[0xF6] = poll, 144 - poll
    data[base + 0x7FE7] = view
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    keys = dict(
        scan="s", edge="e", relief="se", writer="w", combined="sew", both=SELECT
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
