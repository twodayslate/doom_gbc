"""Streamline 40-ray tag merging within the existing bank-110 routine."""

from hashlib import sha256

from compile_relay import PAGE, checksum
from rgb102 import assemble

OFFSET = 109 * PAGE
MERGE = slice(OFFSET + 0x5500, OFFSET + 0x5A00)
PIN = "a4d0ed9310ad8ef6247cb0808a11594bc48ee2e4d4e12c20b686aab521a6ecce"


def apply(data):
    assert sha256(data[MERGE]).hexdigest() == PIN
    code, labels = assemble(__file__)
    assert labels["Combine"] == 0x5500 and labels["Combine.exit"] == 0x566E
    end = labels["CombineEnd"]
    assert end <= 0x5A00
    data[MERGE.start : OFFSET + end] = code[0x5500:end]


def _sample(rom):
    """Collect the actual two-pass CPU cost, tags, attributes and depths."""
    import expand
    from measure90 import camera, shots, VIEW_SHARED

    c = camera(rom)
    gb = c.gb
    m = gb.memory
    clock = []
    outputs = []

    def stamp(enter):
        clock.append(gb._cycles())
        if not enter:
            outputs.append(
                (
                    m[0xD6FD],
                    bytes(m[0xD000:0xD400]),
                    bytes(m[0xC1B8:0xC208]),
                    bytes(m[0xA100:0xA600]),
                    bytes(m[0xB000:0xB028]),
                )
            )

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        gb.hook_register(110, 0x5500, stamp, True)
        gb.hook_register(110, 0x566E, stamp, False)
        for s in shots()[0]:
            if s.background:
                x, y, yaw = s.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
    finally:
        gb.stop(save=False)
    assert len(clock) == 984 and len(outputs) == 492
    assert [v[0] for v in outputs] == [0, 1] * 246
    return outputs, [
        clock[i + 1] - clock[i] + clock[i + 3] - clock[i + 2]
        for i in range(0, len(clock), 4)
    ]


def verify(rom):
    """Test the same candidate ROM with and without this one code change."""
    import build122

    old = bytearray(rom)
    old[MERGE] = build122.TARGET.read_bytes()[MERGE]
    candidate = old.copy()
    apply(candidate)
    assert checksum(candidate) == rom
    a, before = _sample(checksum(old))
    b, after = _sample(rom)
    assert a == b
    assert sum(after) < sum(before)
    return dict(
        draws=len(after),
        left_right_results=len(a),
        before_mean=round(sum(before) / len(before), 2),
        after_mean=round(sum(after) / len(after), 2),
    )
