"""Link the v107 native ray, sector traversal and floor trials."""

from hashlib import sha256
from pathlib import Path
from functools import lru_cache

from bench107 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import ray107
import floor107
import wall107
import build106

DEADLINE, EXTRA = 100, 64
POLL, VIEW = 114, 104
SELECT = "rxcsw"


@lru_cache(maxsize=1)
def traversal():
    return assemble(Path(__file__).with_name("cross107.asm"))


def crossing(rom):
    data = bytearray(rom)
    b = 114 * PAGE
    code, labels = traversal()
    low, high = labels["Record"], labels["RecordEnd"]
    assert low == 0x419F and high <= 0x41EC and labels["FloorPair"] == 0x41C7
    assert rom[b + 0x4C83 : b + 0x4C89] == bytes.fromhex("6b26d8c3c941")
    data[b + 0x4C87] = labels["FloorPair"] & 255
    data[b + low : b + high] = code[low:high]
    return checksum(data)


def parts(rom, flags):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert set(flags) <= set("rxcsw")
    if "r" in flags:
        rom = ray107.patch(rom)
    if "x" in flags:
        rom = crossing(rom)
    if "c" in flags or "s" in flags:
        rom = floor107.patch(rom, clips="s" in flags, crest="c" in flags)
    if "w" in flags:
        rom = wall107.patch(rom)
    return rom


def pace(rom, d=DEADLINE, e=EXTRA, *, poll=POLL, view=VIEW):
    assert 0 < d < 144 and 0 <= e <= d
    data = bytearray(rom)
    base = 237 * PAGE
    for pc, old, new in ((0x7773, build106.DEADLINE, d), (0x7781, build106.EXTRA, e)):
        assert data[base + pc] == old
        data[base + pc] = new
    assert 0 < poll < 144 and 0 < view < 144
    assert data[0xF1:0xF8] == bytes.fromhex("f044d67efe12dc")
    assert data[base + 0x7FE4 : base + 0x7FE9] == bytes.fromhex("f044fe6cd8")
    data[0xF4], data[0xF6] = poll, 144 - poll
    data[base + 0x7FE7] = view
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    keys = {
        "ray": "r",
        "cross": "x",
        "floor": "cs",
        "wall": "w",
        "combined": "rxcsw",
        "both": SELECT,
    }
    out = parts(rom, keys[variant])
    return pace(out) if variant == "both" else out


if __name__ == "__main__":
    rom = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        image = link(rom, trial)
        (OUT / f"{trial}.gbc").write_bytes(image)
        print(trial, sha256(image).hexdigest())
