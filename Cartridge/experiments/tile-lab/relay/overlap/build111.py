"""Link v111 display timing experiments against the pinned v110 native ROM."""

from hashlib import sha256
from functools import lru_cache
from pathlib import Path

import build110
from bench111 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from rgb102 import assemble

DEADLINE, EXTRA, POLL, VIEW = 102, 76, 114, 104
GRID, ROW, LOOKUP, HIT = 122, 126, 98, 100


@lru_cache(maxsize=1)
def native():
    return assemble(Path(__file__).with_name("overlap111.asm"))


def parts(
    rom,
    variant="both",
    *,
    grid=GRID,
    row=ROW,
    lookup=LOOKUP,
    hit=HIT,
    deadline=DEADLINE,
    extra=EXTRA,
    poll=POLL,
    view=VIEW,
):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    assert sha256(rom).hexdigest() == PIN and len(rom) == 512 * PAGE
    assert variant in VARIANTS
    assert all(
        0 < x < 144 for x in (grid, row, lookup, hit, deadline, extra, poll, view)
    )
    assert extra <= deadline
    buf = bytearray(rom)
    source, lab = native()
    code = bytearray(source)
    rays = variant in ("grid", "combined", "both")
    rows = variant in ("rows", "combined", "both")
    assert code[0xE8:0xEA] == bytes.fromhex("fe 00")
    code[0xE9] = grid
    for name, value in (
        ("Admit", lookup if rays or rows else 0),
        ("RowLimit", row),
        ("HitLimit", hit if rows else 0),
    ):
        pc = lab[name]
        assert code[pc : pc + 2] == bytes.fromhex("fe 00")
        code[pc + 1] = value

    def put(bank, addr, expected, patch):
        if isinstance(expected, str):
            expected = bytes.fromhex(expected)
        if isinstance(patch, str):
            patch = bytes.fromhex(patch)
        start = (bank - 1) * PAGE + addr if bank else addr
        end = start + len(patch)
        assert start // PAGE == (end - 1) // PAGE == bank
        assert buf[start:end] == expected, (bank, hex(addr))
        buf[start:end] = patch

    def jump(label, op=0xC3):
        return bytes([op]) + lab[label].to_bytes(2, "little")

    def block(bank, lo, hi, fill):
        start, end = lab[lo], lab[hi]
        put(bank, start, bytes([fill]) * (end - start), code[start:end])

    # Earlier settings are explicit so the combined control keeps v110's cutoffs.
    for pc, old, new in (
        (0x7773, build110.DEADLINE, deadline),
        (0x7781, build110.EXTRA, extra),
        (0x7FE7, build110.VIEW, view),
    ):
        put(238, pc, bytes([old]), bytes([new]))
    put(
        0,
        0xF1,
        "f044d66ffe21dc",
        bytes([0xF0, 0x44, 0xD6, poll, 0xFE, 144 - poll, 0xDC]),
    )
    put(
        238,
        0x761C,
        "cd ec 7f f5 33 1e ff 21 c2 67 cd a7 3e 33 21 6d c2 36 00 f3 21 6a cd 36 00 fb 18 41",
        code[0x761C:0x7638],
    )
    put(238, 0x7FEC, "fa 8a c2 b7 c4 ee 15 f8 09 7e c9", code[0x7FEC:0x7FF7])
    put(234, 0x7B44, "cd f6 15", jump("Lookup", 0xCD))
    block(234, "Lookup", "LookupEnd", 0)

    if rays:
        # Boot copies $d4..$df to HRAM. Both grid exits rejoin at $40ac.
        assert rom[0x181:0x18A] == bytes.fromhex("11 d4 00 21 80 ff 0e 0c f7")
        put(0, 0xE0, b"\xff" * 16, code[0xE0:0xF0])
        for pc in (0x44C9, 0x4500):
            put(115, pc, "da ac 40", "da e0 00")
        put(
            20,
            0x407C,
            "1e e8 21 9c 7e c3 a7 3e 00 00 00",
            code[0x407C : lab["LiveEnd"]],
        )
        put(20, 0x412E, "1e ea 21 45 73 cd a7 3e", code[0x412E:0x4136])
        put(
            20,
            0x41A3,
            b"\x3e\x01\xc9" + bytes(lab["FloorEnd"] - 0x41A6),
            code[0x41A3 : lab["FloorEnd"]],
        )
    elif rows:
        put(20, 0x4000, "fa 96 c1", jump("GridOff"))
        block(20, "GridOff", "GridOffEnd", 0)
    if rays or rows:
        put(255, 0x7C06, "f0 70 f5", jump("Hit"))
        block(255, "Hit", "HitEnd", 255)
    if rows:
        # This CALL is copied into WRAM with the decoder. It runs only
        # after both halves of the ROM bank number have been restored.
        put(255, 0x7CC9, "7b c6 0c", jump("Row", 0xCD))
        put(255, 0x7C89, "3e 01 c9", jump("RowsDone"))
        block(255, "Row", "Hit", 255)
    return checksum(buf)


def link(rom, variant="both"):
    if variant == "both":
        return parts(rom)
    return parts(
        rom,
        variant,
        grid=118,
        row=124,
        lookup=84,
        hit=100,
        deadline=build110.DEADLINE,
        extra=build110.EXTRA,
        poll=build110.POLL,
        view=build110.VIEW,
    )


if __name__ == "__main__":
    data = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        image = link(data, trial)
        (OUT / f"{trial}.gbc").write_bytes(image)
        print(trial, sha256(image).hexdigest())
