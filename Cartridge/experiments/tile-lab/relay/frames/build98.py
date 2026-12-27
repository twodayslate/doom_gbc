"""Link the independent frame timing experiments against the pinned ray build."""

from hashlib import sha256

from bench98 import BEFORE, OUT, PIN, VARIANTS
from compile_relay import PAGE, checksum
import clip98
import sim98

DEADLINE = 72
EXTRA = 48


def schedule(rom, deadline=DEADLINE, extra=EXTRA):
    """Spend early scanlines on commands already queued for this iteration."""
    assert 0 <= extra <= deadline <= 132
    data = bytearray(rom)
    bank = 237 * PAGE  # Bank 238, indexed by CPU address.
    assert data[bank + 0x75CF : bank + 0x75D2] == bytes.fromhex("cd ee 15")
    assert data[bank + 0x7770 : bank + 0x7786] == bytes.fromhex(
        "f8 0a 7e d6 02 28 06 f8 0a 7e 3d 20 09 f0 44 d6 58 3e 00 17 18 07"
    )
    # Retain the redraw, pending_buffer and cached-view guards. The
    # caller has saved BC, the remaining size of its input snapshot.
    data[bank + 0x75CF : bank + 0x75D2] = bytes.fromhex("cd 79 77")  # call $7779
    code = (
        # $7770: replace the two turn-dependent tests with one cutoff.
        bytes([0xF0, 0x44, 0xFE, deadline])  # ldh a,[rLY] / cp deadline
        + bytes.fromhex("38 1a 18 23 00")  # jr c,$7790 / jr $779b / nop
        # $7779: always finish on the last tick in this snapshot.
        + bytes.fromhex("78 b1 ca ee 15")  # ld a,b / or c / jp z,finish_frame
        + bytes([0xF0, 0x44, 0xFE, extra, 0xD8])  # ldh a,[rLY] / cp extra / ret c
        + bytes.fromhex("c3 ee 15")  # jp finish_frame
    )
    assert len(code) == 0x7786 - 0x7770
    data[bank + 0x7770 : bank + 0x7786] = code
    return checksum(data)


def link(rom, *, clip=True, sim=True, pacing=True):
    if not __debug__:
        raise RuntimeError("Use assertions for link verification")
    assert len(rom) == 512 * PAGE and sha256(rom).hexdigest() == PIN
    if clip:
        rom = clip98.patch(rom)
    if sim:
        rom = sim98.patch(rom)
    if pacing:
        rom = schedule(rom)
    return rom


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    base = BEFORE.read_bytes()
    for tag in VARIANTS:
        rom = link(
            base,
            clip=tag in ("clip", "both"),
            sim=tag in ("sim", "both"),
            pacing=tag in ("pacing", "both"),
        )
        (OUT / f"{tag}.gbc").write_bytes(rom)
        print(tag, sha256(rom).hexdigest())


if __name__ == "__main__":
    build()
