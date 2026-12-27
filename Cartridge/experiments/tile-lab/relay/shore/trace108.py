"""Replay the same in-game shoreline inputs with no interrupts or simulation."""

from collections import Counter
from hashlib import sha256
import io
from statistics import mean
from pyboy import PyBoy
from bench108 import BEFORE, OUT, PIN
from build108 import native
from columns102 import save
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, collect, measure
from verify_relief92 import shim


def capture(rom, route):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    inputs = []
    try:
        game = c.view(*pose, VIEW_SHARED)
        m = game.memory

        def panel(_):
            reg = game.register_file
            address = reg.D * 256 + reg.E
            assert address in range(0x59CB, 0x5CCB, 192)
            inputs.append((m[0xFF70] & 7, address, bytes(m[0xD000:0xD420])))

        game.hook_register(236, 0x602F, panel, None)
        result = measure(game, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1]
    return inputs


def replay(name, rom, panels, *, solid_sites=None):
    # Use the existing v92 call harness. Time the entry up to the first
    # instruction after CALL, so the return cost is included on every path.
    data = bytearray(rom)
    for start, end in ((0x100, 0x103), (0x150, 0x190)):
        data[start:end] = shim()[start:end]
    end = shim().index(bytes.fromhex("cd 2f 60"), 0x150, 0x190) + 3
    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=False)
    m = gb.memory
    counts = Counter()
    times = []
    outputs = []
    rows = []
    start_time = None

    def stamp(event):
        nonlocal start_time
        if event == "entry":
            assert start_time is None
            start_time = gb._cycles()
        elif event == "exit":
            times.append(gb._cycles() - start_time)
            start_time = None
        else:
            counts[event] += 1

    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        assert m[0xC001] == 0xA5
        gb.hook_register(0, end, stamp, "exit")
        for addr, label in [(0x602F, "entry"), (0x60BF, "active"), (0x61FC, "mixed")]:
            gb.hook_register(236, addr, stamp, label)
        if solid_sites is not None:
            for pc in solid_sites:
                gb.hook_register(236, pc, stamp, "solid")
        elif name in ("before", "scan"):
            gb.hook_register(236, 0x61D6, stamp, "solid")
        else:
            labels = native()[1]
            for hit in ("dryHit", "wetHit"):
                gb.hook_register(236, labels["Found." + hit], stamp, "solid")
        for route, seq in panels.items():
            counts.clear()
            times.clear()
            cells = 0
            for page, addr, panel in seq:
                assert page in (2, 3)
                cells += sum(
                    144 <= v < 148
                    for i in range(256, 448, 32)
                    for v in panel[i : i + 20]
                )
                m[0xFF70] = page
                m[0xD000:0xD420] = panel
                m[0xC002:0xC004] = addr.to_bytes(2, "little")
                m[0xC000] = 1
                for _ in range(8):
                    gb.tick(1, False)
                    if not m[0xC000]:
                        break
                assert m[0xC000] == 0 and gb.register_file.SP == 0xFFFE
                outputs.append(bytes(m[0xD000:0xD420]))
            assert len(times) == len(seq) and counts["mixed"] + counts["solid"] == cells
            rows.append(
                dict(
                    build=name,
                    route=route,
                    draws=len(times),
                    active_rows=counts["active"],
                    cells=cells,
                    solid=counts["solid"],
                    mixed=counts["mixed"],
                    mean_cycles=round(mean(times), 2),
                    max_cycles=max(times),
                    matched_bytes=len(seq) * 0x420,
                    sha256=sha256(rom).hexdigest(),
                )
            )
    finally:
        gb.stop(save=False)
    return outputs, rows


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rom = BEFORE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    panels = {route: capture(rom, route) for route in CASES[6:]}
    ref, rows = replay("before", rom, panels)
    for name in ("scan", "edge", "both"):
        output, results = replay(name, (OUT / (name + ".gbc")).read_bytes(), panels)
        assert output == ref
        rows.extend(results)
    save(OUT / "shore-trace.csv", rows)
    print(len(ref), "matched in-game panels per build")


if __name__ == "__main__":
    main()
