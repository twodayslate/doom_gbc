"""Link the v103 kernel, height and presentation trials over v102."""

from hashlib import sha256
from pathlib import Path
from bench103 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble
import kernel103

DEADLINE = 82
EXTRA = 60
RANGES = {
    "Drop": (0x4000, 0x407D),
    "Sky": (0x407D, 0x4098),
    "Record": (0x419F, 0x41EC),
    "Choose": (0x41EC, 0x41EF),
    "Change": (0x4214, 0x421E),
    "Both": (0x4665, 0x4687),
    "Lower": (0x4C60, 0x4C90),
    "Rise": (0x4C9C, 0x4D00),
    "FarOnly": (0x4D2A, 0x4D45),
}


def planes_patch(rom):
    base = 114 * PAGE
    bank = rom[115 * PAGE : 116 * PAGE]
    assert (
        sha256(bank).hexdigest()
        == "5252a0d408f24af5fc80ca4e177d9a1d2a4c4e0c0c6232665a16c261e8d0fb12"
    )
    # The lower ceiling is sufficient to reject an invisible pair only
    # when every depth has monotone screen heights, including saturation.
    for depth in range(128):
        rows = [
            rom[base + 0x6A00 + (level // 2) * 256 + 2 * depth + (level & 1)]
            for level in range(40)
        ]
        assert 28 >= max(rows) and rows == sorted(rows, reverse=True)
    code, labels = assemble(Path(__file__).with_name("planes103.asm"))
    assert set(RANGES) == {label[:-3] for label in labels if label.endswith("End")}
    assert labels["FloorPair"] == 0x41C9
    assert 0x49A0 + 44 * 16 <= labels["Lower"]
    out = bytearray(rom)
    for label, (start, end) in RANGES.items():
        limit = labels[label + "End"]
        assert labels[label] == start < limit <= end
        out[base + start : base + limit] = code[start:limit]
    return checksum(out)


def pace(rom, deadline=DEADLINE, extra=EXTRA):
    # Keep v101's weapon window and one-update actor cadence.
    assert 0 <= extra <= deadline < 144
    start = 237 * PAGE
    assert rom[start + 0x7770 : start + 0x7786] == bytes.fromhex(
        "f044fe48381018230078b1caee15f044fe30d8c3ee15"
    )
    data = bytearray(rom)
    data[start + 0x7773] = deadline
    data[start + 0x7781] = extra
    return checksum(data)


def link(rom, *, kernel=True, planes=True, timing=True):
    if not __debug__:
        raise RuntimeError("Enable assertions for link checks")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    if kernel:
        rom = kernel103.patch(rom)
    if planes:
        rom = planes_patch(rom)
    if timing:
        rom = pace(rom)
    return rom


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    source = BEFORE.read_bytes()
    for trial in VARIANTS:
        selected = {
            name: trial in (name, "both") or (trial == "geometry" and name != "timing")
            for name in ("planes", "kernel", "timing")
        }
        result = link(source, **selected)
        assert len(result) == len(source)
        (OUT / f"{trial}.gbc").write_bytes(result)
        print(trial, sha256(result).hexdigest())
