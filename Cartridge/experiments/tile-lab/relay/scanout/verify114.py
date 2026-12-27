"""Check the scheduler in isolation and measure unmodified gameplay separately."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
from itertools import product
import sys
from unittest.mock import patch

from pyboy import PyBoy
import verify110
import verify111
from bench114 import BEFORE, OUT, PIN, SELECT, check_layout
from build114 import BASE, parts
from columns102 import save
from compile_relay import checksum, PAGE
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, collect, measure
from vblank113 import run as switches


def cases():
    # Every LCD line for each weapon with pose zero and a nonzero pose.
    # Also probe both redraw meanings and the unguarded modes at boundaries.
    for gun, pose, delay, line in product(
        range(6), (0, 1, 4), (0, 1, 2, 3, 255), range(154)
    ):
        yield 9, 0, gun, pose, delay, line
    for mode, redraw, pose, delay, line in product(
        (0, 1, 4, 5, 7, 9),
        (0, 1, 2),
        (0, 1),
        (1, 3),
        (0, 101, 102, 113, 114, 143, 144, 146, 147, 148, 153),
    ):
        yield mode, redraw, 1, pose, delay, line


def decisions(rom, new):
    # Fixture only. Replace the LY read with a test byte and return one
    # boolean from the original SEND and DEFER branch targets.
    buf = bytearray(rom)
    buf[0x100:0x103] = bytes.fromhex("c35001")
    setup = bytes.fromhex("f3 af ea ff ff ea 00 30 3e ee ea 00 20 31 80 cf")
    loop = 0x150 + len(setup)
    prog = setup + bytes.fromhex("00 cd 63 77 00 f0 fe a7 28 f6 18 fe")
    buf[0x150 : 0x150 + len(prog)] = prog
    assert buf[BASE + 0x7770 : BASE + 0x7772] == bytes.fromhex("f0 44")
    buf[BASE + 0x7771] = 0xFD
    buf[BASE + 0x7790 : BASE + 0x7793] = bytes.fromhex("3e 01 c9")
    buf[BASE + 0x779B : BASE + 0x779D] = bytes.fromhex("af c9")
    gb = PyBoy(BytesIO(checksum(buf)), window="null", sound_emulated=False)
    records = list(cases())
    counts = Counter()
    errors = []
    m = gb.memory
    i = 0

    def test(enter):
        nonlocal i
        if errors or i == len(records):
            return
        try:
            mode, redraw, gun, pose, delay, line = records[i]
            assert gb.register_file.SP == 0xCF80
            if enter:
                m[0xFFFE] = 0
                m[0xC2FF] = mode
                m[0xC1A6] = redraw
                m[0xC198] = gun
                m[0xC1A0] = pose
                m[0xC1A1] = delay
                m[0xFFFD] = line
                return
            if mode < 5:
                expected = not redraw
            else:
                early = line < (SELECT[1] if new else 102)
                recovery = new and gun in (1, 2) and pose > 0
                expected = (
                    redraw != 1
                    and (early or (new and line >= 147))
                    and (delay not in (1, 2) or recovery)
                )
            assert gb.register_file.A == expected, (records[i], gb.register_file.A)
            counts[gun, expected] += 1
            i += 1
            if i == len(records):
                m[0xFFFE] = 1
        except Exception as err:
            errors.append(err)

    try:
        gb.set_emulation_speed(0)
        gb.hook_register(0, loop, test, True)
        gb.hook_register(0, loop + 4, test, False)
        for _ in range(250):
            gb.tick(1, False)
            if errors:
                raise errors[0]
            if i == len(records):
                break
        assert i == len(records), i
    finally:
        gb.stop(save=False)
    return [
        dict(
            weapon=k,
            immediate=counts[k, False],
            queued=counts[k, True],
            verified=counts[k, False] + counts[k, True],
            sha256=sha256(rom).hexdigest(),
        )
        for k in range(6)
    ]


def late_trace(rom, route):
    """Locate the interrupt relative to the transfer, palette call and LCD switch."""
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    records = []
    window = []
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory

        def step(tag):
            if tag == "start":
                window.clear()
            if not window and tag != "start":
                return
            window.append(
                dict(
                    route=route,
                    event=tag,
                    frame=gb.frame_count,
                    cycles=gb._cycles(),
                    line=m[0xFF44],
                    mode=m[0xFF41] & 3,
                    sha256=digest,
                )
            )
            if tag == "flip":
                if window[-1]["line"] == 0:
                    records.extend(window)
                window.clear()

        digest = sha256(rom).hexdigest()
        for pc, label in (
            (0x7654, "start"),
            (0x7FD9, "recheck"),
            (0x7709, "upload"),
            (0x75F4, "palette"),
            (0x776B, "flip"),
        ):
            gb.hook_register(244, pc, step, label)
        gb.hook_register(0, 0x37CE, step, "timer")
        gb.hook_register(0, 0x0EAC, step, "write_colors")
        timed = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert timed == collect(rom, route, False)[1]
    events = {row["event"]: row["line"] for row in records}
    assert (
        events["recheck"] == 147 and events["upload"] == 148 and events["timer"] == 149
    )
    assert records[-1]["mode"] == 3 and events["flip"] == 0
    return records


def boundary(rom):
    # Replay the exact bad schedule. The diagnostic changes only the
    # line-147 transfer guard, retaining its original queue cutoff of 148.
    test = parts(BEFORE.read_bytes(), "wr", 94, 76, 126, 104)
    trace = late_trace(test, "walkway-offset")
    safe = bytearray(test)
    gate = 243 * PAGE + 0x76FE
    safe[gate : gate + 3] = rom[gate : gate + 3]
    rows = []
    for name, data in (("rejected", test), ("guard", checksum(safe))):
        row = switches(data, "walkway-offset")
        assert (row["late"] == 0) == (name == "guard"), row
        rows.append(dict(test=name, delta=0, **row))
    # A second reproduction is in the released v113 ROM at yaw +6.
    previous = BEFORE.read_bytes()
    pose, keys, n = ROUTES["walkway"]
    newpose = (*pose[:2], (pose[2] + 6) & 255)
    with patch.dict(ROUTES, walkway=(newpose, keys, n)):
        trace.extend(late_trace(previous, "walkway"))
        for name, data in (
            ("v113", previous),
            ("guard", parts(previous, "g")),
            ("selected", rom),
        ):
            row = switches(data, "walkway")
            assert row["late"] == int(name == "v113"), row
            rows.append(dict(test=name, delta=6, **row))
    for route in CASES:
        (x, y, a), buttons, n = ROUTES[route]
        for delta in (0, -4, -2, -1, 1, 2, 4) if route in CASES[-3:] else (0,):
            with patch.dict(ROUTES, {route: ((x, y, (a + delta) & 255), buttons, n)}):
                row = switches(rom, route)
            assert row["late"] == 0, row
            rows.append(dict(test="selected", delta=delta, **row))
    save(OUT / "boundary.csv", rows)
    save(OUT / "late-trace.csv", trace)


def main():
    after = (OUT / "both.gbc").read_bytes()
    check_layout(after)
    if sys.argv[1:] == ["decisions"]:
        rows = [
            dict(build=name, **r)
            for name, rom in (("before", BEFORE.read_bytes()), ("after", after))
            for r in decisions(rom, name == "after")
        ]
        save(OUT / "decisions.csv", rows)
    elif sys.argv[1:] == ["boundary"]:
        boundary(after)
    else:
        with patch.multiple(
            verify110, BEFORE=BEFORE, OUT=OUT, PIN=PIN, check_layout=check_layout
        ):
            verify110.main()
        with patch.multiple(
            verify111, BEFORE=BEFORE, OUT=OUT, check_layout=check_layout
        ):
            verify111.main(prior_overlap=True)


if __name__ == "__main__":
    main()
