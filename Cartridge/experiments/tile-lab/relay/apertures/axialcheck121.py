"""Compare live SM83 grille projection at matched poses and depths."""

from io import BytesIO
from random import Random
from struct import pack

from compile_relay import PAGE, checksum
from pyboy import PyBoy

ENTRY = 0x5DF4
# Native sector 72 spans -3 to 13. The matching eye and horizon select
# the cartridge's precooked mask columns in this corridor.
PROFILE = {0xC740: 253, 0xC741: 13, 0xC2D9: 253, 0xC0BA: 56}


def launch(rom, success, marks):
    """Call the whole linked routine in bank 245. No edits to either projector."""
    data = bytearray(rom)
    assert data[244 * PAGE + ENTRY : 244 * PAGE + ENTRY + 7] == bytes.fromhex(
        "e8ee2100403602"
    )
    data[0x100:0x103] = bytes.fromhex("c35001")
    # Disable interrupts and LCD, establish stack, MBC5 shadow and enable SRAM.
    code = bytes.fromhex(
        "f3 af ea ffff e040 31 00cf 3ef5 e090 ea0020 3e0a ea0000 "
        "af ea00c0 3ea5 ea01c0 fa00c0 b7 28fa cd"
    ) + pack("<H", ENTRY)
    end = 0x150 + len(code)
    code += bytes.fromhex("af ea00c0 18f1")
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    gb.tick(120, False)
    m = gb.memory
    assert m[0xC001] == 165
    m[0xC196] = 0
    m[0xC2FF] = 9
    m[0xC28A] = 0

    def watch(kind):
        marks.append((kind, gb._cycles()))

    gb.hook_register(245, ENTRY, watch, "start")
    gb.hook_register(0, end, watch, "end")
    if success:
        gb.hook_register(109, 0x5200, watch, "trial")
        gb.hook_register(104, success, watch, "fast")
    return gb


def run(gb, pose, depth, faces, offset, clip=None, keys=0):
    m = gb.memory
    for addr, value in PROFILE.items():
        m[addr] = value ^ int(offset == addr)
    m[0xC182:0xC186] = pack("<HH", *pose[:2])
    m[0xC197] = pose[2]
    m[0xC1B8:0xC208] = depth
    m[0xFF70] = 3
    m[2, 0xA740] = len(faces)
    m[2, 0xA744:0xA74A] = bytes(faces).ljust(6, b"\xff")
    m[2, 0xA780] = 0
    m[2, 0xA7F0] = 0
    m[1, 0xB328] = int(clip is not None)
    m[0xC1A5] = keys
    if clip is not None:
        m[1, 0xB300:0xB328], m[1, 0xB330:0xB358] = clip
    m[2, 0xA7DC] = 0
    m[6, 0xDD00:0xDFD0] = b"\xaa" * 720
    m[0xC000] = 1
    for _ in range(60):
        gb.tick(1, False)
        if not m[0xC000]:
            break
    assert not m[0xC000] and gb.register_file.SP == 0xCF00, (
        pose,
        hex(gb.register_file.PC),
    )
    assert m[0xFF70] & 7 == 3 and m[0xCE02] in (0, 1)
    # A clear active flag tells the compositor to ignore all stale lane bytes.
    return bytes(m[6, 0xDD00:0xDFD0]) if m[0xCE02] else b""


def poses():
    rng = Random(121)
    full = tuple(range(6))
    for yaw in (64, 192):
        for y in (
            1841,
            1842,
            1900,
            1972,
            2024,
            2064,
            2080,
            2144,
            2160,
            2161,
            2192,
            2225,
            2276,
            2319,
            2320,
            2351,
            2352,
            2377,
            2416,
            2496,
            2550,
            2588,
            2670,
            2671,
            2692,
            2820,
        ):
            for x in (3689, 3712, 3776, 3808, 3815, 3840, 3904, 3927):
                yield (x, y, yaw), pack("<40H", *([1024] * 40)), full
                depth = [
                    rng.choice((0, 4, 16, 32, 64, 127, 255, 512, rng.randrange(900)))
                    for _ in range(40)
                ]
                yield (x, y, yaw), pack("<40H", *depth), full
    for y, faces in (
        (2100, full),
        (2227, full),
        (1900, (1, 2, 4, 5)),
        (2820, (0, 1, 3, 5)),
    ):
        for x in (3688, 3690, 3808, 3926, 3928):
            for yaw in (64, 192, 63, 193):
                yield (x, y, yaw), pack("<40H", *([800] * 40)), faces


def cases():
    for pose, depth, faces in poses():
        yield pose, depth, faces, None
    for address in PROFILE:
        for y, yaw in ((1972, 64), (2588, 192)):
            yield (3808, y, yaw), pack("<40H", *([800] * 40)), tuple(range(6)), address


def compare(rom, success):
    from build120 import TARGET

    traces = [[], []]
    players = [
        launch(TARGET.read_bytes(), None, traces[0]),
        launch(rom, success, traces[1]),
    ]
    total = active = trials = fast = painted = 0
    costs = [0, 0]
    try:
        for pose, depth, faces, offset in cases():
            for marks in traces:
                marks.clear()
            a, b = (run(g, pose, depth, faces, offset) for g in players)
            assert a == b, (
                pose,
                offset,
                len(a),
                len(b),
                next(((i, u, v) for i, (u, v) in enumerate(zip(a, b)) if u != v), None),
                traces,
            )
            total += 1
            active += bool(a)
            events = [k for k, t in traces[1]]
            trials += "trial" in events
            x, y, yaw = pose
            expected = (
                len(faces) == 6
                and 3689 <= x <= 3927
                and 1842 <= y <= 2925
                and all(
                    40 * r / d <= 511.5 or (40 * r) // d > y - 2160
                    for r in (x - 3688, 3928 - x)
                    for d in range(1, 40, 2)
                )
                and yaw in (64, 192)
                and offset is None
            )
            if success:
                assert events.count("trial") == 1 and events.count("fast") == int(
                    expected
                ), (pose, faces, offset, events, expected)
            if "fast" in events:
                fast += 1
                painted += bool(a)
                for i, marks in enumerate(traces):
                    costs[i] += marks[-1][1] - marks[0][1]
    finally:
        for g in players:
            g.stop(save=False)
    assert active
    return dict(
        cases=total,
        active=active,
        trials=trials,
        fast=fast,
        fast_active=painted,
        v120_cycles=round(costs[0] / max(fast, 1)),
        v121_cycles=round(costs[1] / max(fast, 1)),
    )


def verify(rom):
    stats = compare(rom, 0x4100)
    assert (
        stats["fast_active"]
        and stats["fast"] > stats["fast_active"]
        and stats["trials"] > stats["fast"]
    )
    return {**stats, **verify_cuts(rom)}


def verify_cuts(rom):
    """Match the ordinary clip pass for covered, moving and oblique views."""
    import axial121
    import project121
    from rgb102 import assemble

    _, labels = project121.asm()
    _, fast = assemble(axial121.__file__)
    control = bytearray(rom)
    # Force a cache miss through the generic six-face projector. The
    # generic trim then uses the same depths, layer masks and upper cuts.
    i = 108 * PAGE + labels["Reproject"]
    assert control[i : i + 3] == bytes.fromhex("c30052")
    control[i + 1 : i + 3] = labels["Clear"].to_bytes(2, "little")
    events = []
    a = launch(control, None, [])
    b = launch(rom, 0x4100, events)
    b.hook_register(109, fast["Covered"], lambda k: events.append((k, 0)), "test")
    b.hook_register(109, fast["InPlace"], lambda k: events.append((k, 0)), "trim")
    rng = Random(311)
    count = hidden = in_place = 0
    try:
        for y, yaw in [
            (1972, 64),
            (2000, 64),
            (2001, 64),
            (2200, 64),
            (2511, 192),
            (2512, 192),
            (2692, 192),
            (2352, 192),
            (2112, 66),
        ]:
            for x in (3689, 3760, 3808, 3927):
                for mode in range(12):
                    uniform = mode < 8
                    cuts = (
                        bytes([(20, 21, 28, 24)[mode % 4]] * 40)
                        if uniform
                        else bytes(rng.randrange(29) for _ in range(40))
                    )
                    depth = (
                        bytes([39 if mode < 4 else 40] * 40)
                        if uniform
                        else bytes(rng.randrange(128) for _ in range(40))
                    )
                    walls = pack(
                        "<40H",
                        *(
                            [800] * 40
                            if uniform
                            else [rng.randrange(580) for _ in range(40)]
                        ),
                    )
                    args = (
                        (x, y, yaw),
                        walls,
                        tuple(range(6)),
                        None,
                        (cuts, depth),
                        4 if mode != 11 else 0,
                    )
                    events.clear()
                    expect = run(a, *args)
                    result = run(b, *args)
                    assert expect == result, (x, y, yaw, mode, len(expect), len(result))
                    trace = {k for k, _ in events}
                    count += 1
                    hidden += int("test" in trace and "fast" not in trace)
                    in_place += int("trim" in trace)
    finally:
        a.stop(save=False)
        b.stop(save=False)
    assert hidden and in_place
    return dict(clip_tests=count, hidden=hidden, in_place=in_place)
