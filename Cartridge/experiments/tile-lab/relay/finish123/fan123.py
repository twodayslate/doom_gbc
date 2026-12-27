"""Cache one decoded camera fan in the shared renderer's existing SRAM page."""

from compile_relay import PAGE, checksum
from rgb102 import assemble

BANK = 20
BASE = (BANK - 1) * PAGE
RESET = 233 * PAGE + 0x76BF
TAG = 0xA346
FAN = 0xAE00


def apply(data):
    code, labels = assemble(__file__)
    # Extend prepare_render_buffers' SRAM 1 post-tag clear from 70 to 73 bytes.
    # The separate redraw memset still clears only the 64 post tags.
    assert data[RESET : RESET + 16] == bytes.fromhex(
        "11 46 00 d5 11 00 00 d5 11 00 a3 d5 cd 18 3e e8"
    )
    data[RESET + 1] = 73
    assert data[BASE + 0x407C : BASE + 0x4087] == bytes.fromhex(
        "cd ee 15 1e e8 21 9c 7e c3 a7 3e"
    )
    assert data[BASE + 0x4100 : BASE + 0x4110] == bytes.fromhex(
        "d5 79 ea 1e d6 58 21 00 40 cd a7 3e d1 c3 14 41"
    )
    for name, start, used, pad in (
        ("Live", 0x407F, 8, 0),
        ("Entry", 0x4100, 3, 0),
        ("Lookup", 0x7C00, 0, 255),
    ):
        end = labels[name + "End"]
        assert labels[name] == start and end >= start + used
        assert data[BASE + start + used : BASE + end] == bytes([pad]) * (
            end - start - used
        )
        data[BASE + start : BASE + end] = code[start:end]


def _observe(gb, rom, labels):
    """Check each fan at the point where the live projection consumes it."""
    import struct
    import build118
    import check118

    *_, operand = build118.assembly()
    m, r = gb.memory, gb.register_file
    results, elapsed, branches = [], [], []
    pending = []

    def entered(_):
        pending.append((gb._cycles(), r.B, r.C, r.D, r.E))

    def selected(hit):
        branches.append(hit)

    def consumed(_):
        start, bank, slot, d, e = pending.pop()
        elapsed.append(gb._cycles() - start)
        assert (r.D, r.E) == (d, e)
        group = rom[bank * PAGE + operand]
        assert m[0xD61E] == group
        if labels:
            assert m[1, TAG : TAG + 3] == [bank, slot, group]
        pointers = struct.unpack("<128H", bytes(m[1, FAN : FAN + 256]))
        assert [group * PAGE + p * 2 for p in pointers] == check118.words(
            rom, bank, slot
        )
        results.append((bank, slot, d, e, group, pointers))

    gb.hook_register(BANK, 0x4100, entered, None)
    gb.hook_register(BANK, 0x4114, consumed, None)
    if labels:
        for hit, branch in enumerate(("Miss", "Hit")):
            gb.hook_register(BANK, labels[branch], selected, hit)
    return results, elapsed, branches


def _sample(rom, labels=None):
    import expand
    from measure90 import camera, shots, VIEW_SHARED

    c = camera(rom)
    try:
        # Suppress only the primary 160-column lookup in this emulator.
        m = c.gb.memory
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        results, elapsed, branches = _observe(c.gb, rom, labels)
        for s in shots()[0]:
            if s.background:
                x, y, yaw = s.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
        assert len(results) == 246
        return results, elapsed, branches
    finally:
        c.gb.stop(save=False)


def _routes(rom, labels):
    """Measure actual reuse across changes of origin and interleaved primary hits."""
    from compare_grid90 import camera, ROUTES, VIEW_SHARED, measure

    completed = hits = 0
    for name, (pose, keys, duration) in ROUTES.items():
        c = camera(rom)
        try:
            gb = c.view(*pose, VIEW_SHARED)
            previous = tuple(gb.memory[1, TAG : TAG + 2])
            results, _, branches = _observe(gb, rom, labels)
            run = measure(gb, keys, duration)
            assert not run["overflow"] and run["end_mode"] == 1, name
            # The fixed measurement interval can end during an expansion.
            assert len(results) <= len(branches) <= len(results) + 1
            for result, hit in zip(results, branches[: len(results)], strict=True):
                key = result[:2]
                assert hit == (key == previous), (name, previous, key, hit)
                hits += hit
                completed += 1
                previous = key
        finally:
            c.gb.stop(save=False)
    assert 0 < hits < completed
    return completed, hits


def _live(rom):
    """Drop the active directory page, force live traversal, then restore it."""
    from compare_grid90 import camera, ROUTES, VIEW_SHARED

    c = camera(rom)
    try:
        x, y, yaw = ROUTES["offset"][0]
        gb = c.view(x, y, yaw, VIEW_SHARED)
        m = gb.memory
        initial = m[1, TAG : TAG + 3]
        expected = m[1, FAN : FAN + 256]
        assert initial[0]
        head = 0x4800 + 2 * (y // 128 * 37 + x // 128)
        page = m[BANK, head]
        assert page
        for value in (0, page):
            m[BANK, head] = value
            m[0xC1A6] = 1
            gb.button("right", delay=5)
            gb.tick(30, True)
            if not value:
                assert m[1, TAG] == 0
                m[1, FAN : FAN + 256] = bytes(256)
        assert m[1, TAG : TAG + 3] == initial and m[1, FAN : FAN + 256] == expected
    finally:
        c.gb.stop(save=False)


def _reset(rom):
    import io
    from pyboy import PyBoy
    from banks90 import MODES

    gb = PyBoy(io.BytesIO(rom), window="null", sound_emulated=True, cgb=True)
    gb.set_emulation_speed(0)
    m = gb.memory

    def tap(*buttons, n):
        for b in buttons:
            gb.button(b, delay=9)
        gb.tick(n, True)

    try:
        gb.tick(240, True)
        for i, mode in enumerate((*MODES, MODES[0])):
            if i:
                tap("start", n=90)
                assert m[0xC1A4] == 2
                tap("a", n=42)
            m[1, TAG : TAG + 3] = bytes.fromhex("33 87 35")
            tap("start", "a", n=249)
            assert m[0xC1A4] == 1 and m[0xC2FF] == mode
            assert m[1, TAG : TAG + 3] == [0, 0, 0]
        return len(MODES) + 1
    finally:
        gb.stop(save=False)


def verify(rom):
    """Compare the same cartridge with and without fan retention."""
    import build122
    from statistics import mean

    old = bytearray(rom)
    before = build122.TARGET.read_bytes()
    _, labels = assemble(__file__)
    for name in ("Live", "Entry", "Lookup"):
        span = slice(BASE + labels[name], BASE + labels[name + "End"])
        old[span] = before[span]
    old[RESET + 1] = 70
    candidate = old.copy()
    apply(candidate)
    assert checksum(candidate) == rom
    a, baseline, _ = _sample(checksum(old))
    b, cycles, hits = _sample(rom, labels)
    assert a == b and len(hits) == len(cycles) and sum(cycles) < sum(baseline)
    assert hits == [0, 1] * 123
    completed, reused = _routes(rom, labels)
    _live(rom)
    return dict(
        draws=len(a),
        pointers=128 * len(a),
        reused=sum(hits),
        route_fans=completed,
        route_reused=reused,
        route_pointers=128 * completed,
        resets=_reset(rom),
        live_recovery=True,
        before_mean=round(mean(baseline), 2),
        after_mean=round(mean(cycles), 2),
        warm_mean=round(mean(c for c, h in zip(cycles, hits) if h), 2),
        cold_mean=round(mean(c for c, h in zip(cycles, hits) if not h), 2),
    )
