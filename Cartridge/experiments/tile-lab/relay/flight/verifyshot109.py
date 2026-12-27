"""Compare complete native projectile calls by game tick and at collision limits."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from struct import pack, unpack

from pyboy import PyBoy

from bench109 import BEFORE, OUT, PIN
from columns102 import save
from compile_relay import checksum
from frame98 import ROUTES, VIEW_SHARED, camera
from verifyflight104 import slots

PLAYER = 0xFFFE


def word(m, p):
    return m[p] + 256 * m[p + 1]


def projectile(m, i):
    s, f = slots(i)
    h = 0xDCC0 + 4 * i
    return (
        bytes(m[s : s + 8])
        + bytes(m[f : f + 6])
        + bytes(m[h : h + 4])
        + bytes([m[0xDDD0 + i]])
    )


def live(rom):
    """Pin the simulation input. Compare the native launch and movement returns."""
    c = camera(rom)
    gb = c.gb
    r, m = gb.register_file, gb.memory
    # Hold still during startup, then turn right through the encounter.
    feed = bytes(32) + bytes([1]) * 144
    steps = []
    errors = []
    pending = None
    seed = {}

    def event(tag):
        nonlocal pending
        if errors:
            return
        try:
            tic = word(m, 0xCD12)
            if tag == "command":
                if tic < len(feed):
                    m[5, 0xDE00 + (tic & 511)] = feed[tic]
                return
            if tic >= len(feed):
                return
            assert m[0xFF70] & 7 == 4
            if tag == "start":
                assert pending is None and r.A < 16
                pending = (tic, r.A, r.E, projectile(m, r.A), m[0xC19B])
                if not seed:
                    seed.update(
                        fixed=bytes(m[0xC000:0xCE00]), actors=bytes(m[0xD000:0xE000])
                    )
            else:
                t, i, count, initial, hp = pending
                assert t == tic and count == tag
                steps.append(
                    (
                        t,
                        i,
                        count,
                        initial,
                        hp,
                        projectile(m, i),
                        m[0xC19B],
                        m[0xC19C],
                        m[0xC1A4],
                        bytes(m[0xD000 : 0xD000 + 6 * word(m, 0xC102)]),
                    )
                )
                pending = None
        except Exception as exc:
            errors.append(exc)

    try:
        gb.hook_register(238, 0x7595, event, "command")
        for pc, tag in ((0x5E9F, "start"), (0x4AF2, 1), (0x68D6, 2)):
            gb.hook_register(242, pc, event, tag)
        c.view(*ROUTES["walkway-offset"][0], VIEW_SHARED)
        for _ in range(100):
            gb.tick(5, False)
            if errors:
                raise errors[0]
            if word(m, 0xCD12) > len(feed):
                break
        assert word(m, 0xCD12) > len(feed) and m[0xC1A4] == 1 and not m[0xCD18]
        assert (
            pending is None
            and any(s[2] == 1 for s in steps)
            and any(s[2] == 2 for s in steps)
        )
        assert any(s[6] < s[4] for s in steps)
    finally:
        gb.stop(save=False)
    return steps, seed


@dataclass(frozen=True)
class Case:
    group: str
    player: tuple = (256, 256)
    bodies: tuple = ()
    owner: int = 2
    kind: int = 29
    steps: int = 2
    pos: tuple = (3840, 1280)
    z: int = 0
    dz: int = 0
    xy: tuple = (0, 0, 0, 0, 0, 0)
    fallback: bool = False


def cases():
    for kind in (29, 30, 31):
        radius = 11 if kind == 31 else 6
        for axis in (0, 1):
            for pos in ((3840, 1280), (0, 65535), (65535, 0)):
                for d in (
                    -32768,
                    -32767,
                    -257,
                    -256,
                    -1,
                    0,
                    1,
                    255,
                    256,
                    32767,
                    *[s * (radius + 16 + i) for s in (-1, 1) for i in (-1, 0, 1)],
                ):
                    player = (0, d) if axis else (d, 0)
                    yield Case("player", kind=kind, player=player, pos=pos)
        yield Case("owner", kind=kind, owner=PLAYER, player=(0, 0))
        for z in (-129, -128, -127, 895, 896, 897):
            yield Case("vertical", kind=kind, player=(0, 0), z=z)
        for k, r in ((0, 20), (3, 30), (4, 24), (20, 10)):
            for d in (
                -42,
                -41,
                -40,
                -r - radius,
                1 - r - radius,
                0,
                r + radius - 1,
                r + radius,
                40,
                41,
                42,
            ):
                for p in ((d, 0), (0, d)):
                    yield Case(
                        "body", kind=kind, bodies=((3, *p, k, 0 if k == 20 else 20),)
                    )
        for n in (0, 1, 2, 4, 5, 7, 8, 31, 32, 63, 64, 94, 95):
            yield Case(
                "list", kind=kind, bodies=((4, 45, 0, 0, 20),) * n + ((3, 0, 0, 0, 20),)
            )
        for n in (1, 2, 8, 24, 64, 95, 96):
            yield Case("miss", kind=kind, bodies=((4, 0, 42, 0, 20),) * n)
    for first in (2, 3, 4):
        for fallback in (False, True):
            for kind, state in ((0, 20), (2, 60), (3, 0), (20, 128), (9, 100)):
                yield Case(
                    "priority",
                    owner=2,
                    bodies=((first, 0, 0, kind, state), (5, 0, 0, 0, 20)),
                    fallback=fallback,
                )
    for steps in (1, 2):
        for dz in (-127, -3, -2, -1, 0, 1, 2, 3, 127):
            for x in (-128, -5, -1, 0, 1, 5, 127):
                for frac in (0, 1, 63, 64, 127):
                    yield Case(
                        "motion",
                        steps=steps,
                        dz=dz,
                        xy=(x, -1 - x, frac, 127 - frac, frac, 127 - frac),
                        owner=PLAYER,
                    )
    for z in (-514, -513, -512, -511, 1919, 1920, 1921):
        for dz in (-3, -1, 0, 1, 3):
            yield Case("bounds", z=z, dz=dz)
    for steps in (1, 2):
        for n in (25, 26, 27, 30):
            yield Case("second", steps=steps, player=(n, 0), xy=(3, 0, 0, 0, 0, 0))


def prepare(m, seed, q, i):
    m[0xC000:0xCE00] = seed["fixed"]
    m[0xD000:0xE000] = seed["actors"]
    # Survive direct rocket damage plus its blast, avoiding a death screen
    # that needs a running display interrupt in the isolated harness.
    if q.kind == 31:
        m[0xC19B], m[0xC19C] = 255, 200
    x, y = q.pos
    m[0xB1F0:0xB1F4] = pack("<HH", (x - 512) & 65535, (y - 512) & 65535)
    px, py = q.player
    m[0xC182:0xC186] = pack("<HH", (x + px) & 65535, (y + py) & 65535)
    # The simulated player's support is level 0. The projectile may be
    # lower than that when it crosses a step.
    m[0xC2F9] = 61
    m[0xC500 + 60 * 8 : 0xC502 + 60 * 8] = pack("<bb", -4, 16)
    m[0xC500 + 61 * 8 : 0xC502 + 61 * 8] = pack("<bb", 0, 16)
    m[0xDDB0] = 255 if q.fallback else len(q.bodies)
    for n, (idx, a, b, kind, state) in enumerate(q.bodies):
        addr = 0xD000 + idx * 6
        m[addr : addr + 6] = pack(
            "<HHBB", (x + a) & 65535, (y + b) & 65535, kind, state
        )
        m[0xDC00 + n * 2 : 0xDC02 + n * 2] = pack("<H", addr)
    s, f = slots(i)
    h = 0xDCC0 + 4 * i
    dx, dy, *fract = q.xy
    m[s : s + 8] = pack("<HHBBbb", x, y, q.kind, 1, dx, dy)
    m[f : f + 6] = pack("<hhH", q.z, q.dz, q.owner)
    m[h : h + 4] = bytes(fract)
    m[0xDDD0 + i] = ((q.z >> 7) - 1) & 255


def batches():
    # Hit every slot alone, every hole in a full array, and both sides
    # of the split between slots 5 and 6.
    masks = [0, 0xFFFF, 0xAAAA, 0x5555, 0x60, 0x3F, 0xFFC0, 0x8001]
    for i in range(16):
        masks.extend((1 << i, 0xFFFF ^ (1 << i)))
    for elapsed in (0, 1, 3):
        for mask in masks:
            for mixed in (False, True):
                yield elapsed, mask, mixed


def prepare_batch(m, seed, q):
    prepare(m, seed, Case("batch"), 0)
    elapsed, mask, mixed = q
    # tick_doom_missiles is banked, so the argument is at SP+6 on entry.
    m[0xCF84] = elapsed
    m[0xCCF7] = 1
    for i in range(16):
        kind, state = batch_tag(i, mixed)
        shot, flight = slots(i)
        m[shot : shot + 8] = pack(
            "<HHBBbb", 3840, 1280, kind, state if mask & (1 << i) else 0, 1, -1
        )
        m[flight : flight + 6] = pack("<hhH", 0, 0, PLAYER)
        m[0xDCC0 + 4 * i : 0xDCC4 + 4 * i] = bytes(4)


def batch_tag(i, mixed):
    return (
        ((29, 1), (32, 1), (41, 1), (30, 1), (32, 2), (31, 1), (255, 1))[i % 7]
        if mixed
        else (29, 1)
    )


def check_batch(q, state):
    elapsed, mask, mixed = q
    live = 0
    for i, shot in enumerate(state[0]):
        kind, life = batch_tag(i, mixed)
        if not mask & (1 << i):
            life = 0
        moves = 0
        if life and kind < 41:
            if kind == 32:
                life = max(0, life - elapsed)
            else:
                moves = 2 * elapsed
            live |= int(life > 0)
        assert shot[:6] == pack("<HHBB", 3840 + moves, 1280 - moves, kind, life), (
            q,
            i,
            shot,
        )
    assert state[4] & 1 == live


def isolated(rom, seed, queries, batch=False):
    # Startup stub calls move_missile or tick_doom_missiles, with interrupts
    # disabled. The exit hook sets the HRAM flag after the final case.
    # NOP, CALL, NOP, LDH A,[$fe], AND A, JR Z to start, JR $.
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex(
        "f3 af ea ff ff ea 00 30 3e 0a ea 00 00 3e f2 ea 00 20 e0 90 3e 04 e0 70 31 80 cf"
    )
    start = 0x150 + len(code)
    code += (
        bytes.fromhex("00 cd")
        + pack("<H", 0x67F9 if batch else 0x5E9F)
        + bytes.fromhex("00 f0 fe a7 28 f6 18 fe")
    )
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m, r = gb.memory, gb.register_file
    result = []
    errors = []
    stamp = 0
    lists = []

    def hook(enter):
        nonlocal stamp
        if errors or len(result) == len(queries):
            return
        try:
            assert r.SP == 0xCF80 and m[0xFF90] == 242 and m[0xFF70] & 7 == 4
            q = queries[len(result)]
            i = len(result) % 16
            if enter:
                m[0xFFFE] = 0
                m[0x4000] = 0
                if not result:
                    m[0xA000:0xB000] = bytes([60]) * 4096
                if batch:
                    prepare_batch(m, seed, q)
                else:
                    prepare(m, seed, q, i)
                    r.A, r.E = i, q.steps
                stamp = gb._cycles()
            else:
                state = (
                    tuple(projectile(m, j) for j in range(16))
                    if batch
                    else projectile(m, i),
                    m[0xC19B],
                    m[0xC19C],
                    m[0xC1A4],
                    m[0xCCF7],
                    bytes(m[0xD000 : 0xD000 + 6 * word(m, 0xC102)]),
                )
                # Remove NOP and CALL, retain the native RET.
                result.append((state, gb._cycles() - stamp - 28))
                if len(result) == len(queries):
                    m[0xFFFE] = 1
        except Exception as exc:
            errors.append(exc)

    def check_list(_):
        # Compare before the first batch tic, including the elapsed=0
        # cases. A change in order could affect overlapping explosions
        # without changing the trajectories of independent projectiles.
        if errors or len(result) == len(queries):
            return
        try:
            _, mask, mixed = queries[len(result)]
            expected = bytes(
                i for i in range(16) if mask & (1 << i) and batch_tag(i, mixed)[0] < 41
            )
            assert r.C == len(expected)
            assert not expected or bytes(m[r.SP : r.SP + r.C]) == expected
            lists.append(len(result))
        except Exception as exc:
            errors.append(exc)

    try:
        if batch:
            gb.hook_register(242, 0x6859, check_list, None)
        gb.hook_register(0, start, hook, True)
        gb.hook_register(0, start + 4, hook, False)
        for _ in range(2000):
            gb.tick(1, False)
            if errors:
                raise errors[0]
            if len(result) == len(queries):
                break
        assert len(result) == len(queries), (len(result), hex(r.PC))
        if batch:
            assert lists == list(range(len(queries)))
        return result
    finally:
        gb.stop(save=False)


def expect(q, state):
    """Independent checks on the baseline for cases with known outcomes."""
    shot = state[0]
    hit = shot[4] == 32
    assert state[3] == 1
    radius = 11 if q.kind == 31 else 6
    if q.group == "motion":
        dx, dy, rx, ry, fx, fy = q.xy
        n = q.steps
        assert not hit
        assert unpack("<HH", shot[:4]) == (
            q.pos[0] + dx * n + (fx + n * rx) // 128,
            q.pos[1] + dy * n + (fy + n * ry) // 128,
        )
        assert tuple(shot[16:18]) == ((fx + n * rx) % 128, (fy + n * ry) % 128)
        assert unpack("<h", shot[8:10])[0] == q.z + (q.dz if n == 2 else q.dz // 2)
    if q.group == "player":
        # SDCC's 16-bit abs(-32768) returns -32768, still less than radius.
        assert hit == all(d == -32768 or abs(d) < radius + 16 for d in q.player)
    if q.group == "vertical":
        assert hit == (-128 <= q.z <= 896)
    if q.group == "second":
        assert hit == (q.player[0] - q.steps * 3 < radius + 16)
    if q.group == "body":
        _, x, y, k, _ = q.bodies[0]
        assert hit == (max(abs(x), abs(y)) < radius + {0: 20, 3: 30, 4: 24, 20: 10}[k])
    if q.group in ("list", "owner", "miss"):
        assert hit == (q.group == "list")


def compare(old, new):
    first, seed = live(old)
    second, _ = live(new)
    for a, b in zip(first, second, strict=True):
        assert a == b, ("live projectile mismatch", a[:9], b[:9])
    hits = [s for s in first if s[6] < s[4]]
    hashes = dict(
        before_sha256=sha256(old).hexdigest(), after_sha256=sha256(new).hexdigest()
    )
    rows = [
        dict(
            group="walkway",
            calls=len(first),
            launches=sum(s[2] == 1 for s in first),
            impacts=sum(s[5][4] == 32 for s in first),
            player_hits=len(hits),
            damage_tics=" ".join(str(s[0]) for s in hits),
            hp_after=" ".join(str(s[6]) for s in hits),
            before_cycles="",
            after_cycles="",
            **hashes,
        )
    ]
    queries = list(cases())
    previous = isolated(old, seed, queries)
    actual = isolated(new, seed, queries)
    groups = defaultdict(list)
    for i, (q, (a, t0), (b, t1)) in enumerate(
        zip(queries, previous, actual, strict=True)
    ):
        assert a == b, ("isolated projectile mismatch", i, q, a[:5], b[:5])
        expect(q, a)
        groups[q.group].append((q, a, t0, t1))
    for group, samples in groups.items():
        rows.append(
            dict(
                group=group,
                calls=len(samples),
                launches=sum(q.steps == 1 for q, *_ in samples),
                impacts=sum(s[0][4] == 32 for _, s, *_ in samples),
                player_hits=sum(
                    s[1] < (255 if q.kind == 31 else 100) for q, s, *_ in samples
                ),
                damage_tics="",
                hp_after="",
                before_cycles=sum(t0 for _, _, t0, _ in samples),
                after_cycles=sum(t1 for _, _, _, t1 in samples),
                **hashes,
            )
        )
    groups = list(batches())
    previous = isolated(old, seed, groups, batch=True)
    actual = isolated(new, seed, groups, batch=True)
    for q, (a, _), (b, _) in zip(groups, previous, actual, strict=True):
        assert a == b, ("slot batch mismatch", q, a[:5], b[:5])
        check_batch(q, a)
    rows.append(
        dict(
            group="batch",
            calls=len(groups),
            launches=0,
            impacts=0,
            player_hits=0,
            damage_tics="",
            hp_after="",
            before_cycles=sum(t for _, t in previous),
            after_cycles=sum(t for _, t in actual),
            **hashes,
        )
    )
    print(
        len(first),
        "live calls,",
        len(queries),
        "isolated calls and",
        len(groups),
        "batches matched",
    )
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    old = BEFORE.read_bytes()
    assert sha256(old).hexdigest() == PIN
    save(OUT / "shot-checks.csv", compare(old, (OUT / "both.gbc").read_bytes()))
