"""Trace the neutral ramp and LCDC writes on the two world presenters."""

import io
from pathlib import Path
import sys

from pyboy import PyBoy

from command_history import symbols_for
from record_gameplay import ROUTE
from capture90 import ROM, VIEW_SHARED


def check(path, *, pinned=False, before=False):
    data = path.read_bytes()
    syms = symbols_for(ROM if pinned else path)

    def symbol(name):
        return divmod(syms["_" + name], 65536)

    bank, addr = symbol("video_present")
    start = (bank - 1) * 16384 + addr
    flips = [
        addr + i
        for i in range(symbol("video_hud")[1] - addr)
        if data[start + i : start + i + 2] == bytes.fromhex("e040")
    ]
    assert len(flips) == 2
    gb = PyBoy(io.BytesIO(data), window="null", cgb=True, sound_emulated=True)
    gb.set_emulation_speed(0)
    m = gb.memory
    changes = []
    pages = []
    draws = []
    bad = []
    frame = -1

    def event(kind):
        if frame < 0 or m[0xC2FF] != VIEW_SHARED or m[0xC1A4] != 1:
            return
        if kind == "render":
            # The current SVBK points at the back buffer, which is not
            # necessarily the one already queued for presentation.
            z = m[0xC1AF]
            light = (0, 0, 2, 1)[m[0xC500 + z * 8 + 7] & 3]
            draws.append(frame)
            if not before and light != m[0xD218]:
                bad.append(("stage", frame, z, light, m[0xD218]))
        elif kind == "flip":
            pages.append((frame, m[0xFF44]))
            if not before and m[0xC2FB] != m[m[0xC289], 0xD218]:
                bad.append(("publish", frame, m[0xC2FB], m[m[0xC289], 0xD218]))
        elif m[gb.register_file.SP + 2] == 5:
            changes.append((frame, m[0xFF44]))

    try:
        for a in flips:
            gb.hook_register(bank, a, event, "flip")
        gb.hook_register(*symbol("set_bkg_palette"), event, "palette")
        gb.hook_register(*symbol("project_masked_faces"), event, "render")
        gb.tick(240, True)
        gb.button("start", delay=9)
        gb.tick(249, True)
        held = set()
        frame = 0
        for buttons, duration in ROUTE:
            keys = set(buttons.split("+")) if buttons else set()
            for key in sorted(held - keys):
                gb.button_release(key)
            for key in sorted(keys - held):
                gb.button_press(key)
            held = keys
            for _ in range(duration):
                gb.tick(1, True)
                frame += 1
    finally:
        gb.stop(save=False)
    assert pages and draws and changes and not bad, bad[:5]
    assert min(y for _, y in pages) >= 144
    early = sum(y < 144 for _, y in changes)
    untied = sum(t not in {n for n, _ in pages} for t, _ in changes)
    if not before:
        assert not early and not untied, (changes, pages[:6])
    return dict(
        build=path.stem,
        refreshes=frame,
        draws=len(draws),
        pages=len(pages),
        writes=len(changes),
        visible_writes=early,
        without_flip=untied,
        latest_flip=max(y for _, y in pages),
    )


if __name__ == "__main__":
    print(check(Path(sys.argv[1])))
