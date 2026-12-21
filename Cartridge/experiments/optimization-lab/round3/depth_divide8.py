"""Exact native 24/16 division when quotient fits8 bits, with32-bit fallback.

Standalone kernel proof and matched native argument replay. IRQ/LCD disabled;
kernel savings do not establish full-renderer or gameplay FPS gains.
"""
from pathlib import Path
from collections import Counter
import hashlib,json,random,re,struct,subprocess
from pyboy import PyBoy

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round3/depth-divide8'
OUT.mkdir(parents=True,exist_ok=True)
FAST='''static int32_t source_divide8(void) NAKED {
 __asm
  ; Guard unsigned24/unsigned16 and an8-bit quotient. All other signed32
  ; cases use the exact original divider; inputs remain unchanged.
  ld a,(#0xaf23)
  or a
  jp nz,_shore_divide
  ld a,(#0xaf27)
  ld b,a
  ld a,(#0xaf26)
  or b
  jp nz,_shore_divide
  ld a,(#0xaf24)
  ld e,a
  ld a,(#0xaf25)
  ld d,a
  or e
  jp z,_shore_divide
  ld a,(#0xaf21)
  ld l,a
  ld a,(#0xaf22)
  ld h,a
  cp d
  jp c,53700$
  jp nz,_shore_divide
  ld a,l
  cp e
  jp nc,_shore_divide
53700$:
  ld a,(#0xaf20)
  ld c,a
  ld b,#8
53701$:
  sla c
  rl l
  rl h
  jr c,53702$
  ld a,h
  cp d
  jr c,53703$
  jr nz,53702$
  ld a,l
  cp e
  jr c,53703$
53702$:
  ld a,l
  sub e
  ld l,a
  ld a,h
  sbc d
  ld h,a
  set 0,c
53703$:
  dec b
  jr nz,53701$
  ld a,l
  ld (#0xaf28),a
  ld a,h
  ld (#0xaf29),a
  xor a
  ld (#0xaf2a),a
  ld (#0xaf2b),a
  ld b,a
  ld d,a
  ld e,a
  ret
 __endasm;
}
'''
raw=(ROOT/'experiments/optimization-lab/round2/ray_native.inc').read_text()
helper=raw[raw.index('static uint16_t source_ray_depth'):]
baseline=helper.replace('static uint16_t source_ray_depth','uint16_t baseline_depth')
candidate=helper.replace('static uint16_t source_ray_depth','uint16_t candidate_depth').replace('call _shore_divide','call _source_divide8')
source='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define NAKED __naked
#include "shore_divide.inc"
'''+FAST+baseline+candidate+'''
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 *(uint16_t*)0xc128=*(uint8_t*)0xc127 ? candidate_depth() : baseline_depth();
 *(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(source);(OUT/'helper.inc').write_text(FAST)
rom=OUT/'probe.gbc'
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
q=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000',
                  '-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC',
                  '-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
(OUT/'compile.log').write_text(q.stdout+q.stderr);assert q.returncode==0,q.stdout+q.stderr
symbols={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
times={0:[],1:[]};active={};returns=[];groups=Counter()
def entered(mode):
 def cb(_):
  assert not active
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');active.update(sp=sp,cycles=g._cycles())
  def done(_):
   assert g.register_file.SP==active['sp']+2
   times[mode].append(g._cycles()-active['cycles']);active.clear()
  site=(0,pc);g.hook_register(*site,done,None);returns.append(site)
 return cb
for mode,name in[(0,'baseline_depth'),(1,'candidate_depth')]:
 z=symbols['_'+name];g.hook_register(z>>16,z&65535,entered(mode),None)
def call(n,d,shift):
 before=bytearray([0xa5]*256);before[0x75]=shift;struct.pack_into('<ii',before,0xd0,n,d)
 dn=(d>>shift)if d>0 else 0
 quotient=n//dn if dn else 0
 expected=max(1,quotient)if dn and quotient<32768 else 0
 fast=dn>0 and dn<65536 and n<16777216 and n//dn<256
 groups['fast'if fast else'fallback_or_rejected']+=1
 result=[]
 for mode in(0,1):
  g.memory[3,0xa400:0xa500]=list(before);g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
  g.memory[0xc127]=mode;g.memory[0xc110]=1;count=len(times[mode]);bank=bytes(g.memory[0x4000:0x4020])
  for _ in range(40):
   g.tick(1,False)
   if g.memory[0xc110]==165:break
  else:raise AssertionError('timeout')
  assert not active and len(times[mode])==count+1
  assert bytes(g.memory[3,0xa400:0xa500])==before
  assert bytes(g.memory[0x4000:0x4020])==bank
  assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
  output=int.from_bytes(g.memory[0xc128:0xc12a],'little');assert output==expected,(mode,n,d,shift,output,expected)
  if mode==1 and fast:assert int.from_bytes(g.memory[3,0xaf28:0xaf2c],'little')==n%dn
  g.hook_deregister(*returns.pop());result.append(times[mode][-1])
 return result
trace_path=ROOT/'build/optimization-lab/round3/depth-reuse/report.json';trace=json.loads(trace_path.read_text());records=[]
for scene in trace['records']:
 total=[0,0]
 for row in scene['calls_detail']:
  t=call(row['numerator'],row['denominator'],row['shift']);total=[a+b for a,b in zip(total,t)]
 records.append(dict(scene=scene['name'],calls=scene['calls'],before_cycles=total[0],after_cycles=total[1],reduction_percent=100*(total[0]-total[1])/total[0]))
cases=set()
for d in[1,2,7,255,256,257,32767,32768,65534,65535,65536,16777215,2147483647]:
 for n in[0,1,255,256,65535,65536,16777215,16777216,2147483647,d*255-1,d*255,d*256-1,d*256,d*256+1]:
  if 0<=n<=2147483647:
   for shift in[0,1,5,20,31,32,63]:cases.add((n,d,shift))
rng=random.Random(0xd1818)
for i in range(10000):
 if i%2:
  d=rng.randrange(1,65536);n=rng.randrange(min(16777216,d*256));shift=0
 else:n=rng.randrange(2147483648);d=rng.randrange(-2147483648,2147483648);shift=rng.choice([0,1,5,20,31,63])
 cases.add((n,d,shift))
for c in sorted(cases):call(*c)
g.stop(save=False)
report=dict(status='PASS',method=__doc__,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
 rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),input_trace_sha256=hashlib.sha256(trace_path.read_bytes()).hexdigest(),
 observed_calls=sum(s['calls']for s in trace['records']),directed_random_cases=len(cases),native_returns=sum(map(len,times.values())),
 path_groups=dict(groups),records=records,stack_preserved=True,source_inputs_preserved=True,scratch_canaries_preserved=True,
 exact_fast_remainders=True,limitations=['Only positive source numerator0..INT_MAX is in contract; unsupported divisions fall back unchanged.',
 'Standalone LCD/IRQ disabled and dispatch/CALL costs outside measured matching function entries.',
 'A production adapter must retain guards, normalization, clamping and exact depth ABI.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
