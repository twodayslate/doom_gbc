"""Patch phase, parallax and group selection once per redraw."""

from hashlib import sha256

from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 19 * PAGE
BANK = slice(20 * PAGE, 21 * PAGE)
PIN = "2d470029e167994554535576e562acf3239fc2a6013a1d6d24699356ebd8564e"


def apply(data):
    assert sha256(data[BANK]).hexdigest() == PIN
    code, labels = assemble(__file__)

    def put(pc, chunk):
        data[BASE + pc : BASE + pc + len(chunk)] = chunk

    for name in ("Bridge", "Address", "Select", "Left", "Pass", "Right", "Door"):
        pc, stop = labels[name], labels[name + "End"]
        put(pc, code[pc:stop])
    # Build three tiny upload routines just after each 20-byte selector
    # row. They enter with HL pointing at their own first instruction.
    for src, dst in [(0x4600, 0x7D14), (0x4628, 0x7E14), (0x46C0, 0x7F14)]:
        offsets = data[BASE + src : BASE + src + 20]
        seq = bytes.fromhex("212bd4")  # LD HL,$d42b
        seq += b"".join(bytes((0x3E, o, 0x22)) for o in offsets)
        seq += bytes.fromhex("c31344")  # JP $4413
        assert data[BASE + dst : BASE + dst + len(seq)] == b"\xff" * len(seq)
        put(dst, seq)


def _sample(rom, *, ray_pc=None):
    # Count from the jump into WRAM, before the new selector operands.
    # Starting at bank 20:$4200 would omit the work moved to the prefix.
    import expand
    from measure90 import VIEW_SHARED, camera, shots

    if ray_pc is None:
        ray_pc = 0x40CD if rom[114 * PAGE + 0x40CD] == 0xC3 else 0x40D1
    c = camera(rom)
    gb = c.gb
    m = gb.memory
    rays, kernel, setup = [], [], []

    def probe(t):
        if t == 0:
            kernel.append(gb._cycles())
        elif t == 1:
            kernel[-1] = gb._cycles() - kernel[-1]
            rec = bytes(m[0xD700 : 0xD704 + m[0xFF9C]])
            rays.append((rec, m[0xFF9D] if rec[-1] == 253 else None))
        elif t == 2:
            setup.append(gb._cycles())
        else:
            setup[-1] = gb._cycles() - setup[-1]

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        for i, (bank, pc) in enumerate(
            [
                (115, ray_pc),
                (115, 0x418D),
                (20, 0x4407),
                (115, 0x4098),
            ]
        ):
            gb.hook_register(bank, pc, probe, i)
        for s in shots()[0]:
            if s.background:
                x, y, yaw = s.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
    finally:
        gb.stop(save=False)
    assert len(rays) == len(kernel) == 9840 and len(setup) == 492
    return rays, (sum(kernel) + sum(setup)) / 246


def verify(rom):
    import build124

    reference = bytearray(rom)
    reference[BANK] = build124.TARGET.read_bytes()[BANK]
    trial = reference.copy()
    apply(trial)
    assert checksum(trial) == rom
    rays, before = _sample(checksum(reference))
    final, after = _sample(rom)
    assert rays == final and after < before
    return dict(
        draws=len(rays) // 40,
        rays=len(rays),
        crossings=sum(len(r) // 4 for r, _ in rays),
        before_mean=round(before, 2),
        after_mean=round(after, 2),
    )
