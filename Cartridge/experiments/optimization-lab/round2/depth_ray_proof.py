"""Independent native proof/timing of generic ray staging and normalization.

Literal root ray_native.inc and shore_divide run on SM83. Host expected math
is independent of generated C and compiler tables. No production edits.
"""
from pathlib import Path
import hashlib,json,random,re,statistics,struct,subprocess
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-ray-proof';OUT.mkdir(parents=True,exist_ok=True)
helper=(ROOT/'experiments/optimization-lab/round2/ray_native.inc').read_text()
helper=helper.replace('static void source_advance_ray','void source_advance_ray').replace('static uint16_t source_ray_depth','uint16_t source_ray_depth')
source='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#include <stddef.h>
#define NAKED __naked
#include "shore_divide.inc"
typedef struct {uint8_t a[0x75];uint8_t side;uint8_t b[0xc8-0x76];int32_t along,across,numerator,denominator;} SourceState;
#define S ((SourceState*)0xa400u)
'''+helper+'''
void old_advance(void){S->denominator=S->across;S->across+=S->along;}
uint16_t old_depth(void){
 int32_t d=S->denominator,q;
 if(d<=0)return0;
 for(uint8_t shift=0;shift<S->side;++shift)d/=2;
 if(!d)return0;
 *(int32_t*)0xaf20=S->numerator;*(int32_t*)0xaf24=d;
 q=shore_divide();if(q<1)q=1;if(q>32767)return0;return(uint16_t)q;
}
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 switch(*(uint8_t*)0xc127){case0:source_advance_ray();break;case1:*(uint16_t*)0xc128=source_ray_depth();break;
 case2:old_advance();break;case3:*(uint16_t*)0xc128=old_depth();break;}
 *(volatile uint8_t*)0xc110=165;}}
'''
source=source.replace('return0','return 0').replace('case0','case 0').replace('case1','case 1').replace('case2','case 2').replace('case3','case 3')
(OUT/'probe.c').write_text(source);rom=OUT/'probe.gbc'
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout+p.stderr
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
times={i:[]for i in range(4)};hooks=[];ret=[];active={};sp_samples=[]
def entered(mode):
 def cb(_):
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');assert not active
  active.update(mode=mode,sp=sp,cycles=g._cycles())
  def done(_):
   assert active['mode']==mode and g.register_file.SP==active['sp']+2
   times[mode].append(g._cycles()-active['cycles']);sp_samples.append(active['sp']);active.clear()
  site=(0,pc);g.hook_register(*site,done,None);ret.append(site)
 return cb
for mode,name in[(0,'source_advance_ray'),(1,'source_ray_depth'),(2,'old_advance'),(3,'old_depth')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,entered(mode),None);hooks.append(site)
rng=random.Random(0x51a7)
bounds=[-2147483648,-2147483647,-65536,-32768,-1,0,1,32767,65535,2147483646,2147483647]
advance=[(a,b)for a in bounds for b in bounds]+[(rng.randrange(-2147483648,2147483648),rng.randrange(-2147483648,2147483648))for _ in range(5000)]
depth=set()
for side in list(range(21))+[30,31,32,63]:
 for n in[0,1,32767,32768,65535,104857,2147483646,2147483647]:
  for d in bounds:depth.add((n,d,side))
 for q in[0,1,2,287,288,289,32766,32767,32768,65535]:
  for dn in[1,2,7,255,256,65535]:
   d=dn<<side
   if d>2147483647:continue
   for error in[-1,0,1]:
    n=q*dn+error
    if 0<=n<=2147483647:depth.add((n,d,side))
for _ in range(8000):depth.add((rng.randrange(2147483648),rng.randrange(-2147483648,2147483648),rng.randrange(21)))
depth=sorted(depth)
(OUT/'advance-cases.bin').write_bytes(b''.join(struct.pack('<ii',*v)for v in advance))
(OUT/'depth-cases.bin').write_bytes(b''.join(struct.pack('<iiB',*v)for v in depth))
canary=bytes([0xa5]*256)
def call(mode,before):
 g.memory[3,0xa400:0xa500]=list(before);g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
 g.memory[0xc127]=mode;g.memory[0xc110]=1
 bank=bytes(g.memory[0x4000:0x4020])
 oldcount=len(times[mode])
 for _ in range(40):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',mode))
 assert len(times[mode])==oldcount+1 and not active
 assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
 assert bytes(g.memory[0x4000:0x4020])==bank
 g.hook_deregister(*ret.pop())
 return bytes(g.memory[3,0xa400:0xa500]),int.from_bytes(g.memory[0xc128:0xc12a],'little')
for along,across in advance:
 before=bytearray(canary);struct.pack_into('<ii',before,0xc8,along,across)
 expected=bytearray(before);struct.pack_into('<I',expected,0xcc,(along+across)&0xffffffff);struct.pack_into('<i',expected,0xd4,across)
 for mode in[0,2]:
  after,_=call(mode,before);assert after==expected,('advance',mode,along,across)
groups={'negative_or_zero_D':[],'normalized_zero_D':[],'overflow':[],'valid':[]}
for i,(n,d,side)in enumerate(depth):
 before=bytearray(canary);before[0x75]=side;struct.pack_into('<ii',before,0xd0,n,d)
 if d<=0:q=0;kind='negative_or_zero_D'
 elif (d>>side)==0:q=0;kind='normalized_zero_D'
 else:
  q=n//(d>>side)
  if q>32767:q=0;kind='overflow'
  else:q=max(1,q);kind='valid'
 groups[kind].append(i)
 for mode in[1,3]:
  after,out=call(mode,before)
  assert after==before,('depth changed source state',n,d,side,mode)
  assert out==q,('depth output',n,d,side,mode,out,q)
for site in hooks:g.hook_deregister(*site)
g.stop(save=False)
report=dict(status='PASS',scope=__doc__,helper_sha256=hashlib.sha256((ROOT/'experiments/optimization-lab/round2/ray_native.inc').read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),advance_cases=len(advance),depth_cases=len(depth),native_returns=sum(map(len,times.values())),
 stats={str(mode):dict(calls=len(t),median=statistics.median(t),mean=statistics.mean(t),total=sum(t),min=min(t),max=max(t))for mode,t in times.items()},
 depth_groups={name:dict(cases=len(indices),native_median=statistics.median(times[1][i]for i in indices),old_median=statistics.median(times[3][i]for i in indices),native_total=sum(times[1][i]for i in indices),old_total=sum(times[3][i]for i in indices))for name,indices in groups.items()},
 SP_preserved=True,scratch_boundary_canaries_preserved=True,source_state_canaries_preserved=True,ROM_window_preserved=True,
 caveats=['Only numerator0..INT_MAX is in contract; negative numerators are not a supported source path.','Advance uses explicit modulo32bit host reference, including signed extremes.','Native helper versus release-C staging baseline, both call identical shore_divide; this is kernel timing, not complete gameplay FPS.','Main loop disables interrupts/LCD; final official PCM memory/stack stress remains necessary.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
