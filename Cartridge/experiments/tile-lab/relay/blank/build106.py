"""Overlap gameplay with the display wait on the pinned v105 cartridge."""

from hashlib import sha256
from bench106 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
from build105 import DEADLINE, EXTRA as OLD_EXTRA

VIEW, POLL, EXTRA = 108, 126, 56
AFTER_WEAPON, AFTER_MONSTERS, AFTER_MISSILES = 1, 2, 4
CHECKS = AFTER_WEAPON | AFTER_MONSTERS


def parts(
    rom, redraw=False, view=0, checks=0, poll=POLL, deadline=DEADLINE, extra=OLD_EXTRA
):
    if not __debug__:
        raise RuntimeError("Enable assertions for native link checks")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    assert 0 < deadline < 144 and 0 <= extra <= deadline and 0 <= view < 144
    assert 0 < poll < 144 and 0 <= checks < 8
    data = bytearray(rom)

    def put(bank, pc, old, new):
        code = bytes.fromhex(new)
        expected = bytes.fromhex(old) if old else b"\xff" * len(code)
        assert len(code) == len(expected)
        assert (0x4000 if bank else 0) <= pc <= (0x8000 if bank else 0x4000) - len(code)
        start = (bank - 1) * PAGE + pc if bank else pc
        end = start + len(code)
        assert data[start:end] == expected, (bank, hex(pc))
        data[start:end] = code

    if redraw:
        # CP 5 tests the cache mode. LD A,[redraw] preserves carry. Uncached
        # play keeps the old zero/nonzero decision. In cached play only
        # redraw=1 (initialization) bypasses the scanline and weapon tests.
        put(
            238,
            0x7763,
            "fa a6 c1 b7 20 32 fa ff c2 d6 05 38 20",
            "fa ff c2 fe 05 fa a6 c1 38 09 3d 28 2b",
        )
        # Late cached pages also reach this stub with A=LY >= deadline.
        put(238, 0x7776, "18 23 00", "c3 f7 7f")
        put(238, 0x7FF7, None, "b7 ca 90 77 c3 9b 77")

    if view:
        # BC=0 means the last command. Only PLAY with LY below the
        # threshold may return (RET C) with a queued display page.
        put(238, 0x777B, "ca ee 15", "ca dd 7f")
        put(238, 0x7FDD, None, f"fa a4 c1 3d c2 ee 15 f0 44 fe {view:02x} d8 c3 ee 15")
        # The view may already have polled the page. Drain any remainder
        # before music. The displaced SP+7 becomes SP+9 inside this call.
        put(238, 0x761C, "f8 07 7e", "cd ec 7f")
        put(238, 0x7FEC, None, "fa 8a c2 b7 c4 ee 15 f8 09 7e c9")

    if checks:
        # Fixed bank. Unsigned (LY-poll) < (144-poll) catches the final
        # visible lines. finish_frame checks the pending flag itself.
        # Restore the displaced mode read before the caller's DEC A.
        put(
            0,
            0xF1,
            None,
            f"f0 44 d6 {poll:02x} fe {144 - poll:02x} dc ee 15 fa a4 c1 c9",
        )
        for mask, bank, pc in (
            (AFTER_WEAPON, 238, 0x71D7),
            (AFTER_MONSTERS, 242, 0x5DD6),
            (AFTER_MISSILES, 242, 0x5DFE),
        ):
            if checks & mask:
                put(bank, pc, "fa a4 c1", "cd f1 00")

    put(238, 0x7773, f"{DEADLINE:02x}", f"{deadline:02x}")
    put(238, 0x7781, f"{OLD_EXTRA:02x}", f"{extra:02x}")
    return checksum(data)


def link(rom, variant="both"):
    assert variant in VARIANTS
    if variant in ("both", "combined"):
        return parts(
            rom, True, VIEW, CHECKS, extra=EXTRA if variant == "both" else OLD_EXTRA
        )
    return parts(
        rom,
        redraw=variant == "redraw",
        view=VIEW if variant == "view" else 0,
        checks=CHECKS if variant == "actors" else 0,
    )


if __name__ == "__main__":
    source = BEFORE.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    for trial in VARIANTS:
        data = link(source, trial)
        (OUT / f"{trial}.gbc").write_bytes(data)
        print(trial, sha256(data).hexdigest())
