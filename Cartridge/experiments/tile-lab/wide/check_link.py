"""Exercise native paired decoding and guarded fallback in the width trials.

Tests use emulator observations only. For the exhaustive decoder pass, copy
the recorded grid origin and camera height for moving entries at lookup time
and restore them before live gameplay resumes. The guard probes temporarily
change inputs for lookup only. Neither test is used to report timing.
"""

import io
import math
import struct
import sys

import numpy as np
from pyboy import PyBoy

from cartridges import subset
from command_history import symbols_for
import dense
import depth
import linker
from measure90 import camera, measure, Camera, Mission, Wad, WAD, VIEW_SHARED
from precompute import load, OUT, save
from test_episode_consistency import encounter
from view_modes import TITLE_CYCLE
import window


def check_identity():
    data = bytearray(linker.BASE.read_bytes())
    linker.verify_base(data)
    data[512] ^= 1
    data[334:336] = bytes(2)
    data[334:336] = (sum(data) & 65535).to_bytes(2, "big")
    linker.verify_base(data)
    data[516] ^= 1
    try:
        linker.verify_base(data)
    except ValueError:
        return
    raise AssertionError("Nonidentity byte accepted")


def check_padding(data):
    """Verify all live bytes around each reused sound and combat gap."""
    original = linker.BASE.read_bytes()
    assert len(data) == len(original)
    assert int.from_bytes(data[334:336], "big") == (
        (sum(data) - sum(data[334:336])) & 65535
    )
    # The v90 mixer ends before $7d50 in each of the 30 sample banks.
    # Only the original padding and the aligned free tail may be allocated.
    sounds = list(dense.fills())
    combat = list(dense.combat_fills(original))
    assert len(sounds) == 30 and len(combat) == 18
    for sector, limit in ((sounds, 0x7D50), (combat, 0x8000)):
        for bank, start, end in sector:
            base = (bank - 1) * linker.PAGE
            assert original[base + limit : base + 0x8000] == b"\xff" * (0x8000 - limit)
            for lo, hi in ((linker.PAGE, start), (end, limit)):
                a, b = base + lo, base + hi
                assert original[a:b] == data[a:b], (bank, lo, hi)


def check_entries(data, rows, planes):
    check_padding(data)
    c = camera(data)
    g = c.gb
    m = g.memory
    errors = []
    pending = []
    hits = 0
    corrected = 0

    def watch(kind):
        nonlocal hits, corrected
        if errors:
            return
        try:
            if kind == "entry":
                assert not pending
                pending.append((window.read_origin(g), m[0xC2D9]))
                if group in ("walk", "climb"):
                    corrected += int(pending[-1] != (grid, key[6]))
                    m[0xC186:0xC18A] = struct.pack("<hh", *grid)
                    m[0xC2D9] = key[6]
            else:
                assert kind == "hit", (
                    kind,
                    key.hex(),
                    group,
                    grid,
                    window.read_origin(g),
                )
                k, state, _, payload = depth.snapshot(g, wide=True)
                assert key[:8] == k and grid == window.read_origin(g), (
                    key.hex(),
                    k.hex(),
                    grid,
                    window.read_origin(g),
                )
                assert rows[key][:2] == (state, payload[:-560]), (
                    "depth or clip",
                    k.hex(),
                )
                assert payload[-560:] == expected and m[0xD218] == 0, (
                    "tiles or light",
                    k.hex(),
                )
                original, height = pending.pop()
                m[0xC186:0xC18A] = struct.pack("<hh", *original)
                m[0xC2D9] = height
                hits += 1
        except Exception as e:
            errors.append(e)

    try:
        for h, k in [
            (linker.ENTRY, "entry"),
            (linker.HIT, "hit"),
            (linker.MISS, "miss"),
        ]:
            g.hook_register(*h, watch, k)
        for (key, (_, _, grid, group)), frame in zip(rows.items(), planes, strict=True):
            start = hits
            expected = frame.tobytes()
            c.view(
                *struct.unpack_from("<HHB", key),
                VIEW_SHARED,
                opened=(4,) if key[7] else (),
            )
            if errors:
                raise errors[0]
            assert hits > start and not pending, key.hex()
    finally:
        g.stop(save=False)
    return dict(entries=len(rows), decoder_returns=hits, adjusted_returns=corrected)


def check_transitions(data, rows):
    """Force both paths at one dark camera. Check the owner of every ramp."""
    syms = symbols_for(linker.BASE)

    def address(key):
        return divmod(syms["_" + key], 65536)

    bank, pc = address("video_present")
    base = (bank - 1) * 16384 + pc
    flips = [
        pc + i
        for i in range(address("video_hud")[1] - pc)
        if data[base + i : base + i + 2] == bytes.fromhex("e040")
    ]
    assert len(flips) == 2
    c = camera(data)
    g = c.gb
    m = g.memory
    events = []
    changes = []
    pages = []
    errors = []
    saved = []
    perturb = None
    current = 0

    def event(kind):
        if errors:
            return
        try:
            if kind == "entry":
                assert not saved
                if perturb is not None:
                    addr, bit = perturb
                    saved.append((addr, m[addr]))
                    m[addr] ^= bit
            elif kind in ("hit", "miss"):
                if saved:
                    addr, value = saved.pop()
                    m[addr] = value
                events.append(kind)
                assert (kind == "hit") == (perturb is None), (kind, perturb)
            elif kind == "render":
                staged = 0 if perturb is None else light
                assert m[0xD218] == staged, (m[0xD218], staged, perturb)
            elif kind == "page":
                pages.append(current)
                assert m[0xFF44] >= 144
                assert m[0xC2FB] == m[m[0xC289], 0xD218], ("stale ramp", current)
            elif kind == "palette" and m[g.register_file.SP + 2] == 5:
                changes.append(current)
                assert m[0xFF44] >= 144
        except Exception as e:
            errors.append(e)

    try:
        for key, (_, _, _, group) in rows.items():
            if group in ("walk", "climb") or key[7]:
                continue
            light = (0, 0, 2, 1)[c.m.native[key[5]][7] & 3]
            if light:
                break
        else:
            raise ValueError("Need a relit camera")
        c.view(*struct.unpack_from("<HHB", key), VIEW_SHARED)
        g.tick(28, True)
        assert m[0xC2FB] == 0
        for h, kind in [
            (linker.ENTRY, "entry"),
            (linker.HIT, "hit"),
            (linker.MISS, "miss"),
            (linker.BSP, "bsp"),
            (address("project_masked_faces"), "render"),
            (address("set_bkg_palette"), "palette"),
        ]:
            g.hook_register(*h, event, kind)
        for offset in flips:
            g.hook_register(bank, offset, event, "page")
        # All mutations are undone before BSP execution, including guard misses.
        probes = [
            (0xC182, 1),
            (0xC183, 1),
            (0xC184, 1),
            (0xC185, 1),
            (0xC186, 8),
            (0xC188, 8),
            (0xC1AF, 1),
            (0xC2D9, 1),
            (0xC521, 1),
            (0xC500 + 50 * 8, 1),
            (0xC501 + 50 * 8, 1),
        ]
        for probe in probes:
            for perturb in (probe, None):
                prior = len(events)
                m[0xC1A6] = 1
                for _ in range(24):
                    current += 1
                    g.tick(1, True)
                    if errors:
                        raise errors[0]
                assert len(events) > prior and not saved
                assert m[0xC2FB] == (light if perturb else 0), (
                    probe,
                    events,
                    m[0xC2FB],
                )
        assert len(changes) >= 2 * len(probes) and set(changes) <= set(pages)
    finally:
        g.stop(save=False)
    return dict(
        guard_misses=events.count("miss"),
        restorations=events.count("hit"),
        palette_writes=len(changes),
        untied_writes=len(set(changes) - set(pages)),
    )


def check_modes(data):
    """Cycle every map setting with normal input and re-enter Shared Tiles."""
    g = PyBoy(io.BytesIO(data), window="null", sound_emulated=True, cgb=True)
    g.set_emulation_speed(0)
    m = g.memory
    hits = []

    def hit(_):
        hits.append(m[0xC2FF])

    def tap(*buttons, n=42):
        for b in buttons:
            g.button(b, delay=9)
        g.tick(n, True)

    try:
        g.hook_register(*linker.HIT, hit, None)
        g.tick(240, True)
        tap("start", n=249)
        assert hits and m[0xC1A4] == 1
        for mode in (*TITLE_CYCLE[1:], VIEW_SHARED):
            tap("start", n=90)
            assert m[0xC1A4] == 2
            tap("a")
            assert m[0xC2FF] == mode
            # Simultaneous launch and cycle must confirm the chosen view.
            start = len(hits)
            tap("start", "a", n=240)
            assert m[0xC1A4] == 1 and m[0xC2FF] == mode and m[0xFF40] & 128, mode
            assert bool(len(hits) - start) == (mode == VIEW_SHARED), (mode, hits)
        assert set(hits) == {VIEW_SHARED}
    finally:
        g.stop(save=False)
    return dict(mode_changes=len(TITLE_CYCLE))


def missions(data):
    """Run a live turn with gunfire on each mission and monitor dispatch."""
    wad = Wad(WAD)
    for n in range(1, 10):
        level = Mission(data, wad, n)
        actor, _, x, y, _ = encounter(level)
        tx, ty = level.actors[actor][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        c = Camera(data, level, n, sound=True, readiness_refreshes=900)
        g = c.gb
        calls = []
        try:
            for h, tag in [
                (linker.HIT, "hit"),
                (linker.MISS, "miss"),
                (linker.BSP, "live"),
            ]:
                g.hook_register(*h, calls.append, tag)
            c.view(x, y, yaw, VIEW_SHARED)
            result = measure(g, ["right", "a"], 120)
            assert (
                result["end_mode"] == 1 and not result["overflow"] and result["shots"]
            )
            assert calls.count("miss") == calls.count("live")
            if n > 1:
                assert "hit" not in calls and "live" in calls
            yield dict(
                mission=n,
                hits=calls.count("hit"),
                live=calls.count("live"),
                shots=result["shots"],
                overflow=result["overflow"],
            )
        finally:
            g.stop(save=False)


def run(width=160, cap=713):
    check_identity()
    ids, rows = subset(load(), cap)
    planes = np.load(OUT / f"maps{width}.npy")[ids]
    data = (OUT / f"w{width}.gbc").read_bytes()
    record = {"width": width}
    for fn, args in [
        (check_transitions, (data, rows)),
        (check_modes, (data,)),
        (check_entries, (data, rows, planes)),
    ]:
        result = fn(*args)
        print(result, flush=True)
        record.update(result)
    runs = list(missions(data))
    save(f"check-missions{width}", runs)
    save(f"check-link{width}", [record])
    print(runs, flush=True)


if __name__ == "__main__":
    run(*map(int, sys.argv[1:]))
