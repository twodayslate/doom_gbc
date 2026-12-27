from pathlib import Path
from rgb102 import assemble
from compile_relay import PAGE, checksum

root = Path(__file__).parent


def patch(rom, blocks=True, sight=True):
    code, labels = assemble(root / "window105.asm")
    buf = bytearray(rom)
    for label, bank, addr, end in (
        ("Install", 1, 0x72E9, 0x730F),
        ("Source", 1, 0x6BEF, 0x6C01),
        ("Resident", 1, 0x749E, 0x74E8),
        ("Windows", 245, 0x635D, 0x643E),
    ):
        if not (blocks if bank == 1 else sight):
            continue
        stop = labels[label + "End"]
        assert labels[label] == addr < stop <= end
        o = (bank - 1) * PAGE
        buf[o + addr : o + stop] = code[addr:stop]
    return checksum(buf)
