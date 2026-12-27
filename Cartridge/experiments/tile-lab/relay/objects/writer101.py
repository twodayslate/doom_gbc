"""Order Hangar's strip pages by traversal and fast-path common deck tags."""

from hashlib import sha256

from compile_relay import PAGE, checksum

BANK = 118
BEFORE = "e0c3f76c05390e8c7007ab8c7990ce1e673280ac4faddbb2693bb6a311ccec3b"
ROWS = (0, 1, 3, 2, 6, 7, 5, 4, 12, 13, 9, 8, 10, 11)


def patch(rom: bytes) -> bytes:
    if not __debug__:
        raise RuntimeError("Enable assertions for linking")
    start = BANK * PAGE
    old = rom[start : start + PAGE]
    assert len(rom) == 512 * PAGE and sha256(old).hexdigest() == BEFORE
    assert all(old[0xB00 + t] == 0 for t in (148, 156, *range(233, 256)))
    from build101 import assemble

    machine, labels = assemble("writer")
    blob = machine[PAGE:]
    assert labels["Writer"] == 0x4000 and labels["Finish"] == 0x4430
    assert 0x4430 < labels["WriterEnd"] <= 0x4600
    assert labels["Fast"] == 0x4800 and labels["Remainder"] == 0x4924
    assert 0x4924 < labels["FastEnd"] <= 0x4A00
    bank = bytearray(old)
    # Preserve the join tables, material offsets and lookup pages.
    for lo, hi in ((0, 0x600), (0x800, 0x900), (0x924, 0xA00)):
        bank[lo:hi] = blob[lo:hi]
    assert sorted(ROWS) == list(range(14))
    for i, y in enumerate(ROWS):
        pos = 0x2400 + 512 * i
        origin = 0x2400 + 512 * y
        bank[pos : pos + 512] = old[origin : origin + 512]
    data = bytearray(rom)
    data[start : start + PAGE] = bank
    return checksum(data)
