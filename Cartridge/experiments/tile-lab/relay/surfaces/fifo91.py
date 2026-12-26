"""Protect HBlank DMA from the 35 Hz command producer's WRAM switch."""

from compile_relay import checksum

# First five bytes of the bank save in interrupt_timer.s, then the FIFO
# store and restoration. Only the save moves, preserving the entry ABI.
STORE = 0x3878
OLD = bytes.fromhex("f0 70 5f 3e 05 e0 70 71 7b e0 70")
# Unoccupied ROM0 padding above the interrupt vectors on the pinned build.
STUB = 0x68
CALL = bytes.fromhex("cd 68 00 3e 05")
CODE = bytes.fromhex(
    "f0 55 07 38 09 "  # LDH A,[HDMA5] / RLCA / JR C,.ready
    "f0 41 e6 03 3d fe 02 30 f7 "  # .wait until (STAT & 3) - 1 < 2 (unsigned)
    "f0 70 5f c9"  # .ready LDH A,[SVBK] / LD E,A / RET
)


def protect(rom):
    # In modes 1 and 2 the save, FIFO store and restore finish before
    # the next HBlank. No OAM or sound interrupt is disabled by this patch.
    assert rom[STORE : STORE + len(OLD)] == OLD
    assert STUB + len(CODE) <= 0x80 and rom[STUB : STUB + len(CODE)] == b"\xff" * len(
        CODE
    )
    out = bytearray(rom)
    out[STORE : STORE + len(CALL)] = CALL
    out[STUB : STUB + len(CODE)] = CODE
    return checksum(out)
