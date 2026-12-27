"""Shorten the per-object setup inside rapid_objects in bank 241."""

from hashlib import sha256

from compile_relay import PAGE, checksum

BANK = 241
ENTRY, END = 0x54DD, 0x56E4
ORIGINAL = "fa67353b78669b9b8eaebfa396a0fc89d745720d5d1eced15c201092ff979b81"


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Use assertions to check actor addresses")
    base = (BANK - 1) * PAGE
    assert len(rom) == 512 * PAGE
    assert sha256(rom[base + ENTRY : base + END]).hexdigest() == ORIGINAL
    from build101 import assemble

    machine, labels = assemble("scan")
    end = labels["ScanEnd"]
    assert labels["Scan"] == ENTRY < end <= 0x5642
    code = machine[ENTRY:end]
    data = bytearray(rom)
    data[base + ENTRY : base + end] = code
    return checksum(data)
