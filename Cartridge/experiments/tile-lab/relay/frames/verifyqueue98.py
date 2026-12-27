"""Follow queued pages from the timing decision through the LCDC write.

Observe the linked cartridge without modifying machine state. Reads of WRAM
and VRAM use the banked memory API independently of SVBK and VBK.
"""

from collections import Counter
import csv
from hashlib import sha256
from bench98 import BEFORE, OUT, PIN
from build98 import DEADLINE, EXTRA
from compare_single import ROUTES
from frame98 import CASES, HOOKS
from measure90 import VIEW_SHARED, camera, measure


def snapshot(m, p):
    assert p in (2, 3), p
    n = m[p, 0xD5EF]
    sizes = bytes(m[0xC273:0xC277])
    sprites = tuple(
        bytes(m[1, a : a + 16 * size]) if size else b""
        for a, size in zip((0xD000, 0xD400, 0xD800, 0xDC00), sizes)
    )
    return (
        p,
        bytes(m[p, 0xD000:0xD1C0]),
        bytes(m[p, 0xD200:0xD3C0]),
        bytes(m[0xC000:0xC0A0]),
        sizes,
        m[0xC282],
        n,
        bytes(m[p, 0xD400 : 0xD400 + 16 * n]) if n else b"",
        sprites,
    )


def check(
    rom,
    route,
    new,
    deadline=DEADLINE,
    extra=EXTRA,
    *,
    weapon_window=0,
    view_limit=0,
    defer_redraw=False,
    poll_line=0,
    overlap=None,
    camera_pc=0x761F,
    rollover=256,
    recovery=False,
    report_windows=False,
):
    c = camera(rom)
    pose, buttons, n = ROUTES[route]
    queued = upload = None
    expect_queue = expect_hold = None
    errors = []
    count = Counter()
    lines = []
    ticks = 0
    pending_time = None
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory
        regs = gb.register_file

        def watch(tag):
            nonlocal queued, upload, expect_queue, expect_hold, ticks, pending_time
            if isinstance(tag, int):
                assert expect_queue is None
                guarded = 1 <= m[0xC1A1] <= weapon_window
                safe = recovery and m[0xC198] in (1, 2) and m[0xC1A0] != 0
                eligible = regs.A < tag or regs.A >= rollover
                expect_queue = eligible and (not guarded or safe)
                count["rollovers"] += int(expect_queue and regs.A >= rollover)
                count["recoveries"] += int(expect_queue and guarded)
            elif tag in ("defer", "send"):
                if expect_queue is not None:
                    assert expect_queue == (tag == "defer")
                    count["decisions"] += 1
                    expect_queue = None
                if tag == "defer":
                    assert (
                        queued is None
                        and not m[0xC28A]
                        and (not m[0xC1A6] or (defer_redraw and m[0xC1A6] == 2))
                        and m[0xC2FF] >= 5
                    )
                    count["redraw_pages"] += int(m[0xC1A6] == 2)
                    queued = snapshot(m, m[0xC289])
                    assert pending_time is None
                    pending_time = gb._cycles(), m[0xFF44]
                    ticks = 0
                    count["queued"] += 1
            elif tag == "sim":
                if queued is not None:
                    ticks += 1
                    count["max_ticks"] = max(count["max_ticks"], ticks)
            elif tag == "budget":
                assert queued is not None and m[0xC28A] == queued[0]
                assert expect_hold is None
                if new and (regs.B or regs.C):
                    expect_hold = "test"
                elif view_limit and m[0xC1A4] == 1:
                    expect_hold = "view"
                else:
                    expect_hold = False
                count["budgets"] += 1
            elif tag == "poll":
                # A is the unsigned difference between sampled LY and
                # poll_line. An in-range call must drain any pending page.
                due = regs.A < 144 - poll_line
                assert bool(regs.F & 16) == due
                count["polls"] += 1
                count["poll_uploads"] += int(due and bool(m[0xC28A]))
            elif tag == "polled":
                assert regs.A == m[0xC1A4]
                assert count["poll_uploads"] == count["poll_sent"]
            elif tag == "projection":
                assert expect_hold == "view" and not (regs.B or regs.C)
                assert bool(regs.F & 16) == (regs.A < view_limit)
                expect_hold = regs.A < view_limit
            elif tag == "projected":
                # v111 may overlap the next draw, up to the HUD boundary.
                if overlap:
                    count["music_pending"] += int(queued is not None)
                else:
                    assert queued is None and not m[0xC28A]
            elif tag == "render":
                if queued is not None:
                    assert m[0xC28A] == queued[0] and m[0xC289] != queued[0]
                    count["render_pending"] += 1
            elif tag == "hud_ready":
                assert queued is None and not m[0xC28A]
            elif tag == "test":
                assert expect_hold == "test" and (regs.B or regs.C)
                assert bool(regs.F & 16) == (regs.A < extra)
                expect_hold = regs.A < extra
            elif tag == "ret":
                assert isinstance(expect_hold, bool) and bool(m[0xC28A]) == expect_hold
                if expect_hold:
                    count["extra_ticks" if regs.B or regs.C else "view_holds"] += 1
                expect_hold = None
            elif tag == "present":
                assert upload is None
                if poll_line and count["poll_uploads"] > count["poll_sent"]:
                    assert queued is not None
                    count["poll_sent"] += 1
                upload = snapshot(m, m[0xC28A] or m[0xC289])
                if queued is not None:
                    assert m[0xC28A] == queued[0]
                    assert upload == queued, [
                        i for i, (a, b) in enumerate(zip(upload, queued)) if a != b
                    ]
                    count["unchanged"] += 1
                    queued = None
            elif tag in ("flip", "flip2"):
                ly = m[0xFF44]
                assert 144 <= ly <= 153, ly
                lines.append(ly)
                if upload is None:
                    assert len(lines) == 1
                    return
                addr = 0x9C00 if m[0xFF40] & 8 else 0x9800
                for bank in (0, 1):
                    assert bytes(m[bank, addr : addr + 448]) == upload[bank + 1], bank
                assert bytes(m[0xFE00:0xFEA0]) == upload[3]
                p, _, _, _, _, gun, _, details, sprites = upload
                for i, a in enumerate((0x8000 + 16 * gun, 0x8580, 0x8000, 0x8300)):
                    data = sprites[i]
                    if data:
                        assert bytes(m[i // 2, a : a + len(data)]) == data, (i, a)
                for i in range(0, len(details), 64):
                    dst = (0x8980 if p == 2 else 0x8C00) + 320 * (i // 64)
                    data = details[i : i + 64]
                    assert bytes(m[1, dst : dst + len(data)]) == data
                if pending_time is not None:
                    # End of a deferred presentation. Translate elapsed CPU
                    # clocks to lines at double speed and discount the partial
                    # scanout from queueing to the first available blank.
                    start, at = pending_time
                    error = gb._cycles() - start - 912 * (ly - at)
                    skipped = round(error / (912 * 154))
                    assert abs(error - 912 * 154 * skipped) < 912, (
                        error,
                        skipped,
                        at,
                        ly,
                    )
                    assert skipped >= 0
                    count["wraps"] += skipped
                    # A page queued after the last legal transfer start
                    # targets the next blank. Keep the raw wrap count too.
                    if at >= rollover:
                        assert skipped >= 1
                        skipped -= 1
                        count["next_blank"] += 1
                    count["max_missed"] = max(count["max_missed"], skipped)
                    count["late_pages"] += int(skipped > 0)
                    count["deferred_flips"] += 1
                    count["missed_blanks"] += skipped
                    pending_time = None
                count["displayed"] += 1
                upload = None

        previous = None

        def hook(tag):
            nonlocal previous
            # A timer interrupt can preempt POP BC after PyBoy has already
            # called its hook. RETI then visits that PC a second time with
            # the same stack. Each legitimate return follows a budget call.
            stamp = tag, regs.SP
            if tag == "ret" and previous == stamp:
                return
            previous = stamp
            if not errors:
                try:
                    watch(tag)
                except Exception as e:
                    errors.append((route, tag, gb.frame_count, e))

        for tag in ("sim", "present", "flip", "flip2"):
            gb.hook_register(*HOOKS[tag], hook, tag)
        steps = {0x7790: "defer", 0x779B: "send", 0x75D2: "ret"}
        if new:
            steps.update({0x7772: deadline, 0x7779: "budget", 0x7782: "test"})
        else:
            steps.update({0x777F: 88, 0x7788: 64, 0x75CF: "budget"})
        if poll_line:
            gb.hook_register(0, 0x00F7, hook, "poll")
            gb.hook_register(0, 0x00FD, hook, "polled")
        if view_limit:
            steps.update({0x7FE8: "projection", camera_pc: "projected"})
        if overlap:
            steps.update({0x774E: "hud_ready", 0x77CD: "hud_ready"})
            gb.hook_register(234, 0x7B44, hook, "render")
        for pc, tag in steps.items():
            gb.hook_register(238, pc, hook, tag)
        result = measure(gb, buttons, n)
        if errors:
            raise AssertionError(errors[0]) from errors[0][-1]
        assert result["end_mode"] == 1 and not result["overflow"]
        assert count["displayed"] > 10
        assert count["queued"] == count["unchanged"] + int(queued is not None)
        assert count["queued"] == count["deferred_flips"] + int(
            pending_time is not None
        )
        return dict(
            route=route,
            fps=result["world_fps"],
            hold_ms=result["longest_hold_ms"],
            first_ammo_ms=result["first_ammo_drop_ms"],
            **(
                {
                    k: count[k]
                    for k in ("rollovers", "recoveries", "wraps", "next_blank")
                }
                if report_windows
                else {}
            ),
            **{
                k: count[k]
                for k in (
                    "decisions",
                    "queued",
                    "unchanged",
                    "budgets",
                    "extra_ticks",
                    "max_ticks",
                    "displayed",
                    "deferred_flips",
                    "missed_blanks",
                    "max_missed",
                    "late_pages",
                )
            },
            **(
                {
                    "view_holds": count["view_holds"],
                    "redraw_pages": count["redraw_pages"],
                }
                if view_limit or defer_redraw
                else {}
            ),
            **(
                {"polls": count["polls"], "poll_uploads": count["poll_uploads"]}
                if poll_line
                else {}
            ),
            **(
                {
                    "music_pending": count["music_pending"],
                    "render_pending": count["render_pending"],
                }
                if overlap is not None
                else {}
            ),
            min_ly=min(lines),
            max_ly=max(lines),
        )
    finally:
        c.gb.stop(save=False)


def run():
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    rows = []
    for name, path in (("before", BEFORE), ("after", OUT / "both.gbc")):
        rom = path.read_bytes()
        for route in CASES:
            row = dict(
                build=name,
                **check(rom, route, name == "after"),
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
    assert sum(r["extra_ticks"] for r in rows) > 0
    with (OUT / "queue-checks.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()
