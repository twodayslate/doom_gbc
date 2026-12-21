"""Native SM83 proof of the exact original/trial endpoint projection blocks.

The two C blocks are extracted from the candidate generator. Original exact
scale/divide backends run on hardware instructions; independent host integer
ceil defines both expected screens. Cache/span equivalence is proved separately.
"""
from pathlib import Path
import hashlib
import json
import random
import re
import statistics
import struct
import subprocess
import sys
from pyboy import PyBoy

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).parent))
from edge_lazy import OLD, NEW
from edge_lazy_math import BOUND, old, trial

OUT = ROOT/'build/optimization-lab/round3/edge-lazy/proof'
OUT.mkdir(parents=True, exist_ok=True)
divide = (ROOT/'plugins/phobos/engine/include/shore_divide.inc').read_text()
math = (ROOT/'experiments/optimization-lab/round3/edge_q256_base.inc').read_text()
source = '''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define NAKED __naked
typedef struct { uint16_t x,y;int32_t z,l;int16_t screen;} ProjectedVertex;
'''+math+divide+'''
static int32_t divide(int32_t n,int32_t d){*(int32_t*)0xaf20=n;*(int32_t*)0xaf24=d;return shore_divide();}
static int32_t scale32(int32_t n,int8_t f){*(int32_t*)0xaf38=n;*(int8_t*)0xaf3c=f;return shore_scale();}
void original_screen(ProjectedVertex *out){
'''+OLD+'''
}
void trial_screen(ProjectedVertex *out){
'''+NEW+'''
}
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 ProjectedVertex *out=(ProjectedVertex*)0xc140;
 out->l=*(int32_t*)0xc120;out->z=*(int32_t*)0xc124;
 if(*(uint8_t*)0xc12e)trial_screen(out);else original_screen(out);
 *(int16_t*)0xc128=out->screen;*(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(source)
rom = OUT/'probe.gbc'
lcc = str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
p = subprocess.run([lcc, '-Wl-j', '-Wf--std-sdcc11', '-Wf--max-allocs-per-node', '-Wf50000', '-Wm-yt0x1e', '-Wm-yo4', '-Wm-ya4', '-Wm-yC', '-o', str(rom), str(OUT/'probe.c')], capture_output=True, text=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr)
assert p.returncode == 0, p.stdout+p.stderr
symbols = {k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x\w+)$', rom.with_suffix('.noi').read_text(), re.M)}
g = PyBoy(str(rom), window='null')
g.set_emulation_speed(0)
for _ in range(400):
    g.tick(1,False)
    if g.memory[0xc110] == 113:
        break
else:
    raise AssertionError('boot')
costs = [[], []]
active = {}
returns = []
hooks = []


def entered(mode):
    def hook(_):
        assert not active
        sp = g.register_file.SP
        pc = int.from_bytes(g.memory[sp:sp+2], 'little')
        active.update(mode=mode, sp=sp, start=g._cycles())

        def returned(_):
            assert active['mode'] == mode and g.register_file.SP == active['sp']+2
            costs[mode].append(g._cycles()-active['start'])
            active.clear()

        g.hook_register(0,pc,returned,None)
        returns.append((0,pc))
    return hook


for mode,name in enumerate(['original_screen', 'trial_screen']):
    z = symbols['_'+name]
    site = (z>>16,z&65535)
    g.hook_register(*site,entered(mode),None)
    hooks.append(site)

cases = set()
for depth in [-BOUND,-1,0,1,2,3,79,80,81,255,256,257,65535,65536,BOUND]:
    lateral = [-BOUND,BOUND,-1,0,1,-depth-1,-depth,-depth+1,depth-1,depth,depth+1]
    if depth > 0:
        for screen in range(-64,225,4):
            cut = depth*(screen-80)//80
            lateral.extend([cut-1,cut,cut+1])
    cases.update((l,depth) for l in lateral if abs(l) <= BOUND)
rng = random.Random(0x1a2e)
cases.update((rng.randrange(-BOUND,BOUND+1),rng.randrange(-BOUND,BOUND+1)) for _ in range(5000))
cases = sorted(cases)
digest = hashlib.sha256()
groups = {'behind': [[],[]], 'offscreen': [[],[]], 'interior': [[],[]]}
for lateral,depth in cases:
    digest.update(struct.pack('<ii',lateral,depth))
    for mode,expected in enumerate([old(lateral,depth),trial(lateral,depth)]):
        g.memory[0xc120:0xc128] = list(struct.pack('<ii',lateral,depth))
        g.memory[0xc12e] = mode
        g.memory[0xc140:0xc14e] = [0xa5]*14
        g.memory[3,0xaf00:0xaf20] = [0x5a]*32
        g.memory[3,0xaf40:0xaf80] = [0x5a]*64
        state = bytes(g.memory[3,0xa400:0xa600])
        before = len(costs[mode])
        g.memory[0xc110] = 1
        for _ in range(20):
            g.tick(1,False)
            if g.memory[0xc110] == 165:
                break
        else:
            raise AssertionError(('timeout',lateral,depth,mode))
        assert len(costs[mode]) == before+1 and not active
        actual = int.from_bytes(g.memory[0xc128:0xc12a],'little',signed=True)
        assert actual == expected, (lateral,depth,mode,expected,actual)
        assert bytes(g.memory[0xc140:0xc144]) == bytes([0xa5]*4)
        assert bytes(g.memory[0xc144:0xc14c]) == struct.pack('<ii',depth,lateral)
        assert bytes(g.memory[3,0xaf00:0xaf20]) == bytes([0x5a]*32)
        assert bytes(g.memory[3,0xaf40:0xaf80]) == bytes([0x5a]*64)
        assert bytes(g.memory[3,0xa400:0xa600]) == state
        group = 'behind' if depth<=0 else 'offscreen' if abs(lateral)>=depth else 'interior'
        groups[group][mode].append(costs[mode][-1])
        g.hook_deregister(*returns.pop())
for site in hooks:
    g.hook_deregister(*site)
g.stop(save=False)
stats = lambda values:dict(calls=len(values),mean=statistics.mean(values),median=statistics.median(values),min=min(values),max=max(values))
report = dict(status='PASS',method=__doc__,source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),shore_divide_sha256=hashlib.sha256(divide.encode()).hexdigest(),cases=len(cases),native_returns=2*len(cases),case_digest=digest.hexdigest(),groups={k:{'original':stats(v[0]),'trial':stats(v[1])}for k,v in groups.items()},SP_preserved=True,source_state_preserved=True,xy_z_l_preserved=True,scratch_canaries_preserved=True,limitations=['Native standalone proof disables LCD and interrupts and extracts projection blocks; full renderer compilation and cache/span proofs remain separate evidence.','Timer/PCM preservation is checked by the separately authenticated full-renderer stress test.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
