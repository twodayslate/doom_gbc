"""Link the native projectile setup and height tests into bank 242."""

from hashlib import sha256
from compile_relay import PAGE, checksum
from rgb102 import assemble


def patch(rom, mode="ia"):
    if not __debug__:
        raise RuntimeError("Enable assertions for the missile linker")
    assert (
        sha256(rom[242 * PAGE : 243 * PAGE]).hexdigest()
        == "97c09437e95003e2bde88df122502ad98ae7158625e96c3f42db8f6aa6584206"
    )
    assert mode in ("i", "a", "ia")
    code, lab = assemble(__file__)
    data = bytearray(rom)
    base = 241 * PAGE
    for flag, label, end in [("i", "Init", 0x5F9B), ("a", "Admit", 0x616D)]:
        if flag not in mode:
            continue
        lo, hi = lab[label], lab[label + "End"]
        assert lo < hi <= end
        data[base + lo : base + hi] = code[lo:hi]
    return checksum(data)
