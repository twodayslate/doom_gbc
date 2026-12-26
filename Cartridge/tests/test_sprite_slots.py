"""Test the six-entry shortlist with off-screen neighbors on both sides.

Inject a controlled cluster only at filter_actors entry. Observe its return
inside a disposable CGB session. No changes are written to the ROM or save.
"""

import io, struct, sys
from pathlib import Path
from pyboy import PyBoy
from command_history import symbols_for
from view_modes import select_title_view


def verify(rom, baseline=False):
    data = rom.read_bytes()
    sy = symbols_for(rom)
    bank, target = divmod(sy["_filter_actors"], 65536)
    caller = sy["_doom_main"] >> 16
    code = data[caller * 16384 : (caller + 1) * 16384]
    call = bytes([30, bank, 33, target & 255, target >> 8, 205])
    assert code.count(call) == 1
    finish = 0x4000 + code.index(call) + 8
    gb = PyBoy(io.BytesIO(data), window="null", cgb=True, sound_emulated=True)
    gb.set_emulation_speed(0)
    mem = gb.memory
    found = []
    errors = []
    active = []

    def inject(_):
        if found or active or errors:
            return
        try:
            assert mem[0xC2FF] == 5 and mem[0xC23E] == 0
            x, y = struct.unpack("<HH", bytes(mem[0xC182:0xC186]))
            mem[0xC197] = 0
            # Six near centers at x = -48 or 208. Two further objects
            # lie inside the playfield. Insertion order must survive culling.
            offsets = [
                (20, -32),
                (20, 32),
                (24, -40),
                (24, 40),
                (28, -46),
                (28, 46),
                (100, 0),
                (118, 18),
            ]
            payload = b"".join(
                struct.pack("<HHBB", x + dx, y + dy, 13, 1) for dx, dy in offsets
            )
            mem[4, 0xD000 : 0xD000 + len(payload)] = list(payload)
            mem[4, 0xD8FF] = 255
            mem[4, 0xD900:0xD910] = list(struct.pack("<8H", *range(8)))
            mem[0xC271:0xC273] = [8, 0]
            active.append(True)
        except Exception as exc:
            errors.append(repr(exc))

    def inspect(_):
        if not active or found or errors:
            return
        try:
            sp = gb.register_file.SP
            if mem[sp + 1] != caller or mem[sp + 2] + 256 * mem[sp + 3] != finish:
                return
            seen = list(struct.iter_unpack("<HHhBBb", bytes(mem[0xC208:0xC23E])))[
                : mem[0xC23E]
            ]
            found.append([(id_, z, x) for id_, z, x, *_ in seen])
        except Exception as exc:
            errors.append(repr(exc))

    try:
        gb.tick(180, False)
        select_title_view(gb, 5)
        gb.hook_register(bank, target, inject, None)
        gb.hook_register(0, sy["___sdcc_bcall_ehl"] + 10, inspect, None)
        gb.button("start", 6)
        for _ in range(450):
            gb.tick(1, False)
            if found or errors:
                break
        print("Selected (id,depth,screen x)", found)
        assert not errors and len(found) == 1, (errors, found)
        if baseline:
            assert (
                all(x < -32 or x >= 192 for _, _, x in found[0]) and len(found[0]) == 6
            )
        else:
            assert [i for i, z, x in found[0]] == [6, 7] and all(
                0 <= x < 160 for i, z, x in found[0]
            )
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    verify(Path(sys.argv[1]), "--baseline" in sys.argv)
