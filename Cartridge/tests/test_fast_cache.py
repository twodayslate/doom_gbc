"""Check both renderer caches across the episode and the live mask list on map 6.

Run from the cartridge directory with a ROM, a geometry fixture and an output
path. The hooks observe CPU instructions and RAM. Only the camera fixture
changes spawn data before a run. The game handles turning, firing and timing.
"""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import struct

from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


def register(gb, data, symbol, pattern, fn):
    """Match a unique instruction sequence within its native code bank."""
    bank = symbol >> 16
    code = data[bank * 16384 : (bank + 1) * 16384]
    sig = bytes.fromhex(pattern)
    assert code.count(sig) == 1, (bank, pattern)
    gb.hook_register(bank, 0x4000 + code.index(sig), fn, None)


class Probe:
    def __init__(self, gb, data, symbols):
        self.mem = gb.memory
        self.columns = []
        self.counts = Counter()
        self.faces = Counter()
        for pattern, callback in (
            ("f0a85f1600fe0a38033e1393e0ab", self.begin),
            ("afea004021b0ff2a", self.trace),
            ("7922f0a322f0a422f0a222", self.store),
            ("fa40a3127de0a97ce0aac9", self.pin),
        ):
            register(gb, data, symbols["_render_source_bsp"], pattern, callback)
        start = symbols["_project_masked_faces"]
        gb.hook_register(start >> 16, start & 65535, self.finish, None)
        # Check the *live* SRAM window after each possible presentation.
        # A preceding sprite retirement restores bank 0 and leaves the
        # physical cell at A740 visible until this loop selects bank 2.
        bank = start >> 16
        code = data[bank * 16384 : (bank + 1) * 16384]
        call = b"\xcd" + symbols["_poll_frame"].to_bytes(2, "little")
        pc = code.index(call, start & 16383, symbols["_behind_mask"] & 16383) + 3
        assert code[pc : pc + 5] in (
            bytes.fromhex("2100403602"), bytes.fromhex("3e02ea0040")
        )
        gb.hook_register(bank, 0x4000 + pc + 5, self.check_bank, None)

    def begin(self, _):
        if self.mem[0xffa8] == 0:
            self.columns = []
        self.columns.append({"ray": True, "post": False, "store": False})

    def trace(self, _):
        if self.columns:
            self.columns[-1]["ray"] = False

    def store(self, _):
        if self.columns:
            self.columns[-1]["store"] = True

    def pin(self, _):
        if self.columns:
            self.columns[-1]["post"] = not self.columns[-1]["store"]

    def finish(self, _):
        if len(self.columns) != 20:
            return  # Ignore a partial first draw when installing probes.
        for col in self.columns:
            self.counts["columns"] += 1
            self.counts["ray"] += col["ray"]
            self.counts["post"] += col["post"]
            self.counts["either"] += col["ray"] or col["post"]
        self.columns = []

    def check_bank(self, _):
        n = self.mem[2, 0xa740]
        assert self.mem[0xa740] == n
        assert self.mem[0xa744 : 0xa744 + n] == self.mem[2, 0xa744 : 0xa744 + n]
        self.faces[n] += 1


def run(rom, wad, output):
    data = rom.read_bytes()
    symbols = symbols_for(rom)
    fixture = Wad(wad)
    results = []
    for number in range(1, 10):
        m = Mission(data, fixture, number)
        addr = m.spawn[0] * 16384 + m.spawn[1]
        spawn = struct.unpack_from("<HHB", data, addr)
        i, _, x, y, _ = encounter(m)
        tx, ty = m.actors[i][:2]
        angle = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        total = Counter()
        for pose, buttons in ((spawn, ["right"]), ((x, y, angle), ["right", "a"])):
            c = Camera(data, m, number, sound=True, readiness_refreshes=900)
            try:
                gb = c.view(*pose, 5)
                probe = Probe(gb, data, symbols)
                stressed = number == 6 and len(buttons) == 1
                metrics = measure(gb, buttons, 1200 if stressed else 300)
                assert not metrics["overflow"] and probe.counts["columns"] > 0
                if stressed:
                    assert set(probe.faces) == {6}
                total.update(probe.counts)
                results.append(dict(mission=number, buttons=buttons, counts=probe.counts,
                                    face_lists=probe.faces, metrics=metrics))
            finally:
                c.gb.stop(save=False)
        assert total["ray"] and total["post"], (number, total)
        print(number, dict(total), flush=True)
    output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rom", "wad", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    run(args.rom, args.wad, args.output)

