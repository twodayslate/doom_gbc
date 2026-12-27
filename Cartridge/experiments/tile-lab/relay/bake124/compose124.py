"""Compile column and tile dispatch in place, keeping all texture and depth data."""

from pathlib import Path
from tempfile import TemporaryDirectory

import writer108
from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 117 * PAGE
CODE = [
    slice(BASE + i, BASE + j)
    for i, j in [(0x4000, 0x4600), (0x4800, 0x4900), (0x4924, 0x4A00)]
]

TABLE = slice(BASE + 0x4B8F, BASE + 0x4C00)
SPANS = (*CODE, TABLE)


def link():
    """Keep the established bank layout and reuse the wall stream more often."""
    src = Path(writer108.__file__).with_suffix(".asm").read_text()
    start = src.index("        ld a,[de]\n        IF y==1")
    end = src.index(".advance{d:y}\n    ENDR", start)
    body = Path(__file__).with_suffix(".asm").read_text()
    src = src[:start] + body + src[end:]
    # n is the visit index in the Gray-code row order, not screen y.
    # Rejoin at the first skipped row through visit 10. Later visits have
    # too few wall cells remaining to amortize setting up the stream again.
    gate = "IF y==1 || y==3"
    assert src.count(gate) == 1
    src = src.replace(gate, "IF n>0 && n<11")
    with TemporaryDirectory() as d:
        p = Path(d) / "writer.asm"
        p.write_text(src)
        return assemble(p)


def apply(data):
    """Install specialized rows and encode tags 143..255 in the old table."""
    code, labels = link()
    assert (
        labels["Writer"] == 0x4000
        and labels["Finish"] == 0x4430
        and labels["WriterEnd"] <= 0x4600
    )
    old, _ = assemble(writer108.__file__)
    for span in CODE:
        local = slice(span.start - BASE, span.stop - BASE)
        assert data[span] == old[local]
        data[span] = code[local]

    # ADD A reconstructs aligned offsets and identifies deck (Z) or edge (C).
    previous = data[TABLE]
    assert (
        len(previous) == 113
        and previous[0] == 1
        and all((a & 1) == 0 for a in previous[1:])
    )
    # The short-circuit checks must refer only to deck entries.
    assert all(previous[tag - 143] == 0 for tag in (148, 156, *range(233, 256)))
    data[TABLE] = bytes([255]) + bytes(a // 2 for a in previous[1:])


def sample(rom):
    import expand
    from measure90 import VIEW_SHARED, camera, shots

    c = camera(rom)
    gb = c.gb
    m = gb.memory
    times = []
    tiles = []

    def record(_):
        times.append(gb._cycles())
        tiles.append(bytes(m[0xD000:0xD400]))

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        gb.hook_register(118, 0x4000, record, False)
        gb.hook_register(118, 0x4430, record, True)
        for s in shots()[0]:
            if s.background:
                x, y, yaw = s.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
    finally:
        gb.stop(save=False)
    assert len(times) == 492
    return tiles, [b - a for a, b in zip(times[0::2], times[1::2], strict=True)]


def verify(rom):
    import build123

    before = build123.TARGET.read_bytes()
    old = bytearray(rom)
    for span in SPANS:
        old[span] = before[span]
    rebuilt = old.copy()
    apply(rebuilt)
    assert checksum(rebuilt) == rom
    original = checksum(old)
    tiles, a = sample(original)
    new, b = sample(rom)
    assert tiles == new
    assert sum(b) < sum(a)
    return dict(
        draws=len(a),
        cells=len(a) * 280,
        synthetic_panels=synthetic(original, rom),
        before_mean=round(sum(a) / len(a), 2),
        after_mean=round(sum(b) / len(b), 2),
    )


def synthetic(original, candidate):
    """Stress test all 4 KiB of input/output WRAM per panel."""
    import verify95

    boot = verify95.shim()
    count = 0
    with (
        verify95.worker(original, boot) as before,
        verify95.worker(candidate, boot) as after,
    ):
        for kind, number, bank, panel, _ in verify95.synthetic():
            args = ((kind, number, bank), bank, panel)
            assert before(*args) == after(*args), args[0]
            count += 1
    assert count == 4237
    return count
