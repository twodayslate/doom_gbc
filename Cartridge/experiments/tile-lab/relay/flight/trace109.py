"""Time the native projectile stages and check every cached pointer count."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
from random import Random
from struct import pack
from pyboy import PyBoy

from bench109 import BEFORE, OUT, PIN
from columns102 import save
from compile_relay import checksum
from frame98 import ROUTES, VIEW_SHARED, camera, collect, measure

# Mark the beginning of each interval. The engine calls move_missile both
# when a projectile spawns and when ticking the live list. Ignore spawns
# here so the totals match the standalone tick_doom_missiles timing.
STAGES = {
    0x67F9: "collect",
    0x6802: "list",
    0x6859: "batch",
    0x5E9F: "init",
    0x5F9B: "motion",
    0x6085: "sector",
    0x608D: "height",
    0x616D: "contact",
    0x6706: "finish",
    0x68D6: "resume",
    0x68FB: "live",
    0x694B: "end",
}


def profile(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    trace = []
    try:
        gb = c.view(*pose, VIEW_SHARED)

        def capture(tag):
            trace.append((tag, gb._cycles()))

        for pc, label in STAGES.items():
            gb.hook_register(242, pc, capture, label)
        result = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1]
    elapsed, visits = Counter(), Counter()
    batches = cycles = 0
    start = None
    prior, last = None, 0
    for label, now in trace:
        if label == "collect":
            assert start is None
            start = now
            local, count = Counter(), Counter()
        elif start is None:
            continue
        else:
            local[prior] += now - last
        if label == "end":
            assert sum(local.values()) == now - start
            elapsed.update(local)
            visits.update(count)
            cycles += now - start
            batches += 1
            start = None
        else:
            count[label] += 1
            prior, last = label, now
    assert batches > 0 and batches == visits["list"] == visits["batch"]
    assert visits["resume"] == visits["init"]
    rows = [
        dict(
            stage=stage,
            visits=visits[stage],
            cycles=elapsed[stage],
            cycles_per_tick=round(elapsed[stage] / batches, 2),
        )
        for stage in elapsed
    ]
    rows.append(
        dict(
            stage="total",
            visits=batches,
            cycles=cycles,
            cycles_per_tick=round(cycles / batches, 2),
        )
    )
    return rows


def copies(rom):
    # Call collect_bodies in bank 242 with valid grid metadata. The
    # destination touches the XY array exactly at count 96.
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c35001")
    pre = bytes.fromhex("f3 af ea ff ff ea 00 30 3e f2 ea 00 20 3e 04 e0 70 31 80 cf")
    base = 0x150 + len(pre)
    boot = pre + bytes.fromhex("00 cd d2 41 00 f0 fe a7 28 f6 18 fe")
    data[0x150 : 0x150 + len(boot)] = boot
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    seen = []
    errors = []
    rng = Random(109)
    m = gb.memory
    stack = []

    def probe(enter):
        try:
            if errors or len(seen) == 97:
                return
            assert gb.register_file.SP == 0xCF80 and m[0xFF70] & 7 == 4
            n = len(seen)
            if enter:
                m[0xFFFE] = 0
                m[0xD8F9] = 96
                m[0xD8FA:0xD8FC] = pack("<H", 192)
                m[0xC271:0xC273] = pack("<H", 192)
                m[0xD8FD] = n
                m[0xDDB0] = 255
                buf = rng.randbytes(448)
                m[0xDB40:0xDD00] = buf
                stack.append((gb._cycles(), buf))
            else:
                time, buf = stack.pop()
                state = bytes(m[0xDB40:0xDD00])
                assert (
                    state == buf[:192] + buf[: 2 * n] + buf[192 + 2 * n :]
                    and m[0xDDB0] == n
                )
                seen.append(gb._cycles() - time - 28)
                if len(seen) == 97:
                    m[0xFFFE] = 1
        except Exception as error:
            errors.append(error)

    try:
        gb.set_emulation_speed(0)
        gb.hook_register(0, base, probe, True)
        gb.hook_register(0, base + 4, probe, False)
        for _ in range(200):
            gb.tick(1, False)
            if errors:
                raise errors[0]
            if len(seen) == 97:
                break
        assert len(seen) == 97
        return seen
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    rows = []
    for label, path in (("before", BEFORE), ("after", OUT / "both.gbc")):
        rom = path.read_bytes()
        digest = sha256(rom).hexdigest()
        checks = copies(rom)
        if label == "before":
            before = checks
        for row in profile(rom, "walkway-offset"):
            rows.append(dict(build=label, **row, sha256=digest))
        print(label, rows[-1])
    save(
        OUT / "body-copy.csv",
        [
            dict(count=i, matched_bytes=448, before_cycles=x, after_cycles=y)
            for i, (x, y) in enumerate(zip(before, checks, strict=True))
        ],
    )
    save(OUT / "projectile-trace.csv", rows)
