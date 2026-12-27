"""Link the v104 terminal wall and projectile trials against the pinned v103 ROM."""

from hashlib import sha256
from pathlib import Path
from bench104 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import flight104

# Keep the shutter entry at $4468 and the publishing boundary at $446e.
# Tail occupies the gap after the slot seeds and before the ramp tables.
RANGES = {
    "Trim": (0x4405, 0x4468),
    "Publish": (0x446E, 0x44EE),
    "Tail": (0x496A, 0x49A0),
    "Finish": (0x4D00, 0x4D2A),
    "Aperture": (0x4D9C, 0x4E00),
}


DEADLINE = 78


def schedule(rom):
    # Narrow the interval where an upload can be queued. The extra
    # command cutoff and the separate firing policy are unchanged.
    spot = 237 * PAGE + 0x7773
    assert rom[spot - 3 : spot + 3] == bytes.fromhex("f044fe523810")
    result = bytearray(rom)
    result[spot] = DEADLINE
    return checksum(result)


def walls(rom):
    code, labels = assemble(Path(__file__).with_name("walls104.asm"))
    assert set(RANGES) == {k[:-3] for k in labels if k.endswith("End")}
    offset = 114 * PAGE
    data = bytearray(rom)
    for k, (lo, limit) in RANGES.items():
        end = labels[k + "End"]
        assert labels[k] == lo < end <= limit
        data[offset + lo : offset + end] = code[lo:end]
    return checksum(data)


def link(rom, variant="both"):
    if not __debug__:
        raise RuntimeError("Enable assertions for native link checks")
    assert len(rom) == PAGE * 512 and sha256(rom).hexdigest() == PIN
    assert variant in VARIANTS
    if variant in ("walls", "combined", "both"):
        rom = walls(rom)
    if variant not in ("walls", "timing"):
        rom = flight104.patch(rom, {"init": "i", "height": "a"}.get(variant, "ia"))
    if variant in ("both", "timing"):
        rom = schedule(rom)
    return rom


if __name__ == "__main__":
    source = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        data = link(source, trial)
        assert len(data) == len(source)
        (OUT / f"{trial}.gbc").write_bytes(data)
        print(trial, sha256(data).hexdigest())
