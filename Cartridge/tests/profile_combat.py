"""Measure banked call time on the production ROM with the PyBoy cycle counter.

Each span contributes to the innermost active banked function. Interrupts,
fixed code and static calls are charged to the caller. Unobserved entries
at the start of a run fall under "other". Always benchmark FPS separately.
"""
from argparse import ArgumentParser
from collections import Counter
import json
import math
from pathlib import Path

from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


class Profile:
    def __init__(self, gb, rom):
        self.gb = gb
        self.stack = []
        self.calls = Counter()
        self.time = Counter()
        symbols = symbols_for(rom)
        self.names = {v: k[1:] for k, v in symbols.items() if k.startswith('_') and v > 65535}
        # GBDK saves the caller bank, selects the callee bank, then RST 20
        # calls the JP HL vector. Stack depth at both breakpoints must agree.
        start = symbols['___sdcc_bcall_ehl']
        data = rom.read_bytes()
        assert data[0x20] == 0xe9
        assert data[start:start+11] == bytes.fromhex('f090f57be090ea0020e7e1')
        gb.hook_register(0, start+3, self.enter, None)
        gb.hook_register(0, start+10, self.leave, None)
        self.last = self.begin = gb._cycles()

    def charge(self):
        now = self.gb._cycles()
        self.time[self.stack[-1][1] if self.stack else 'other'] += now - self.last
        self.last = now

    def enter(self, _):
        self.charge()
        r = self.gb.register_file
        addr = r.E << 16 | r.HL
        name = self.names.get(addr, hex(addr))
        if self.stack and self.stack[-1] == (r.SP, name):
            return  # A breakpoint can be retried at a refresh boundary.
        assert not self.stack or self.stack[-1][0] > r.SP, (r.SP, name, self.stack)
        self.stack.append((r.SP, name))
        self.calls[name] += 1

    def leave(self, _):
        self.charge()
        if self.stack and self.stack[-1][0] == self.gb.register_file.SP:
            self.stack.pop()

    def summary(self):
        self.charge()
        total = self.last - self.begin
        return {k: dict(pct=round(v*100/total,2), cycles=v, calls=self.calls[k])
                for k, v in self.time.most_common()}


def profile(args):
    data = args.rom.read_bytes()
    result = []
    for n in args.missions:
        mission = Mission(data, Wad(args.wad), n)
        i, j, x, y, _ = encounter(mission)
        tx, ty = mission.actors[i][:2]
        yaw = round(math.atan2(ty-y, tx-x)*256/math.tau) % 256
        for mode in args.modes:
            camera = Camera(data, mission, n, sound=True, readiness_refreshes=900)
            try:
                gb = camera.view(x, y, yaw, mode)
                memory = gb.memory
                active = int.from_bytes(memory[0xc271:0xc273], 'little')
                indices = list(memory[4,0xd8f8:0xd8fa]) if args.indexed else None
                counter = Profile(gb, args.rom)
                metrics = measure(gb, ['right','a'], args.refreshes)
                calls = counter.summary()
                result.append(dict(mission=n, mode=mode, active=active, ai_and_solids=indices,
                                   metrics=metrics, profile=calls))
                print(n, mode, active, indices, metrics['LCD_fps'],
                      [(k, v['pct']) for k,v in list(calls.items())[:8]], flush=True)
            finally:
                camera.gb.stop(save=False)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')


if __name__ == '__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('--rom', required=True, type=Path)
    p.add_argument('--wad', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--refreshes', type=int, default=300)
    p.add_argument('--missions', type=int, nargs='+', default=[1,3,5,8])
    p.add_argument('--modes', type=int, nargs='+', default=[1])
    p.add_argument('--indexed', action='store_true')
    profile(p.parse_args())
