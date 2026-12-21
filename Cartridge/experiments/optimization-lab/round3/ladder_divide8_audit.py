"""Independent direct-native short-divider proof; no FPS claims.

Unlike the renderer wrapper, the direct ABI adapter reaches every fallback
guard, including negative numerators/denominators and zero divisors. An
observational native branch hook counts actual 17th-bit remainder carries.
LCD/IRQs are disabled; IRQ safety is separately source-audited, not proved
by these isolated arithmetic calls.
"""
from pathlib import Path
from collections import Counter
import hashlib,json,random,re,struct,subprocess
from pyboy import PyBoy

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round3/ladder-divide8-audit'
OUT.mkdir(parents=True,exist_ok=True)
helper=(ROOT/'build/optimization-lab/round3/depth-divide8/helper.inc').read_text()
source='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define NAKED __naked
#define static
#include "shore_divide.inc"
'''+helper+'''
void main(void) {
 __asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);
 *(uint8_t*)0xc110=113;
 while(1) if(*(volatile uint8_t*)0xc110==1) {
  *(uint32_t*)0xc128=source_divide8();
  *(volatile uint8_t*)0xc110=165;
 }
}
'''
(OUT/'probe.c').write_text(source)
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
rom=OUT/'probe.gbc'
q=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000',
 '-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC',
 '-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
(OUT/'compile.log').write_text(q.stdout+q.stderr);assert q.returncode==0,q.stdout+q.stderr
raw=rom.read_bytes()
symbols={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
entry=symbols['_source_divide8'];shore=symbols['_shore_divide']
assert entry<0x4000 and shore<0x4000
# SLA C / RL L / RL H / JR C: this hook observes F before the carry jump.
pattern=bytes.fromhex('cb21cb15cb1438')
carry_pc=raw.index(pattern,entry,entry+160)+6
assert raw.count(pattern)==1
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
state={};counts=Counter();examples={};stack=[]
def fallback(_):
 assert state and not state['fallback']
 assert bytes(g.memory[3,0xaf20:0xaf28])==state['inputs']
 state['fallback']=True;counts['native_fallback_entries']+=1
def carry(_):
 assert state
 counts['native_fast_iterations']+=1
 if g.register_file.F&0x10:
  counts['native_17th_bit_carries']+=1
  state['carries']+=1
  if 'carry'not in examples:examples['carry']=[state['n'],state['d']]
def entered(_):
 assert state and not stack
 sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');stack.append((sp,pc))
 def returned(_):
  s,p=stack.pop();assert g.register_file.SP==s+2
  state['returned']=True
 site=(0,pc);state['return_hook']=site;g.hook_register(*site,returned,None)
g.hook_register(0,entry,entered,None);g.hook_register(0,shore,fallback,None);g.hook_register(0,carry_pc,carry,None)
def signed_quotient(n,d):
 if not d:return 0
 q=abs(n)//abs(d)
 return (-q if(n<0)^(d<0)else q)&0xffffffff
def call(n,d,label):
 inputs=struct.pack('<ii',n,d)
 state.clear();state.update(n=n,d=d,inputs=inputs,fallback=False,carries=0,returned=False)
 fast=0<=n<16777216 and 0<d<65536 and(n>>8)<d
 before=bytes((i*37+11)&255 for i in range(256))
 g.memory[3,0xa400:0xa500]=list(before)
 g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
 g.memory[3,0xaf20:0xaf28]=list(inputs)
 g.memory[0xc110]=1
 for _ in range(40):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',n,d))
 assert state['returned']and not stack
 assert state['fallback']==(not fast),(n,d,fast,state)
 assert bytes(g.memory[3,0xaf20:0xaf28])==inputs
 assert bytes(g.memory[3,0xa400:0xa500])==before
 assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
 got=int.from_bytes(g.memory[0xc128:0xc12c],'little')
 assert got==signed_quotient(n,d),(n,d,got,signed_quotient(n,d))
 if fast:
  assert int.from_bytes(g.memory[3,0xaf28:0xaf2c],'little')==n%d
  counts['fast_remainders_checked']+=1
  if state['carries']:counts['fast_cases_with_17th_bit_carry']+=1
 counts['calls']+=1;counts[label]+=1
 g.hook_deregister(*state['return_hook'])
# Every positive16-bit divisor, largest supported quotient and remainder.
# Exercises the high-remainder carry path for every divisor above32768.
for d in range(1,65536):call(d*256-1,d,'all_u16_denominators_q255_rmax')
for d in[1,2,3,7,127,128,255,256,257,32767,32768,32769,65534,65535]:
 for quotient in[0,1,2,127,128,254,255]:
  for remainder in sorted({0,min(1,d-1),d//2,max(0,d-2),d-1}):
   call(d*quotient+remainder,d,'directed_fast')
rng=random.Random(0x17b17)
for _ in range(1500):
 d=rng.randrange(1,65536);call(rng.randrange(d*256),d,'random_fast')
for n in[-2147483648,-16777216,-65536,-1,0,1,255,256,65535,16777215,16777216,2147483647]:
 for d in[-2147483648,-65536,-65535,-1,0,1,255,256,65535,65536,16777215,2147483647]:
  call(n,d,'signed_and_guard_boundaries')
for _ in range(500):call(rng.randrange(-2147483648,2147483648),rng.randrange(-2147483648,2147483648),'random_signed')
g.stop(save=False)
report=dict(status='PASS',method=__doc__,helper_sha256=hashlib.sha256(helper.encode()).hexdigest(),
 original_proof_report_sha256=hashlib.sha256((ROOT/'build/optimization-lab/round3/depth-divide8/report.json').read_bytes()).hexdigest(),
 source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(raw).hexdigest(),
 carry_hook=dict(pc=carry_pc,preceding_bytes=pattern.hex(),observes_carry_before_jump=True),counts=dict(counts),examples=examples,
 assertions=['Exact full32-bit quotient under direct DEBC ABI including signed/zero fallback guards.',
 'Exact full32-bit fast remainder; each positive16-bit divisor with quotient255 and remainderD-1.',
 'Guard-predicted fast/fallback path equals observed shore_divide entries.',
 'Original AF20/AF24 argument bytes intact at every fallback entry and after every return.',
 'Exact return-stack balance; source A400..A4FF and AF1F/AF40 canaries preserved.'],
 limitations=['Isolated LCD/IRQ-disabled arithmetic test; not gameplay, interrupt injection, timing or FPS proof.',
 'One q/r pair exhausts divisors; other quotient/remainder pairs are bounded directed/random samples.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
