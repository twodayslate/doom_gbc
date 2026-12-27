"""Index the active yaw directly and shorten repeated height projections."""

from pathlib import Path
from tempfile import TemporaryDirectory

import bands124
import build124
from compile_relay import PAGE
from rgb102 import assemble

BASE = 114 * PAGE


def apply(data):
    old = build124.TARGET.read_bytes()

    def link(code, labels, names):
        for name in names:
            a, b = labels[name], labels[name + "End"]
            region = slice(BASE + a, BASE + b)
            assert data[region] == old[region]
            data[region] = code[a:b]

    code, labels = assemble(__file__)
    assert labels["EnterRay"] == 0x40CD
    link(code, labels, ("Yaw", "Clear"))
    # Yaw offsets now come from WRAM. The old fourth field held a
    # fixed sample angle which has been unused since subpixel passes.
    for x in range(20):
        p = BASE + 0x5580 + 4 * x
        assert int.from_bytes(data[p : p + 2], "little") == 0xA700 + 28 * x
        data[p + 3] = 0x2B + x
    # The carry from SRL selects the odd row of the same height pair.
    # Reassemble each block so its branch displacement follows the code.
    src = Path(bands124.__file__).with_suffix(".asm").read_text()
    macro = "    xor a\n    add [hl] ; $d4 + clamped signed height, carry clear\n    rra\n    ld h,a"
    assert src.count(macro) == 1
    with TemporaryDirectory() as d:
        f = Path(d) / "project.asm"
        f.write_text(src.replace(macro, "    ld h,[hl]\n    srl h"))
        code, labels = assemble(f)
    link(code, labels, ("Drop", "Dry", "Near", "Deck", "Inner", "Far", "Rise"))
