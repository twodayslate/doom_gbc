"""Exact source-local unrolled band-search experiment; no production changes.

Native old/new kernel tests cover each threshold +/-1 and clip extremes,
plus seeded depths. Host exhaustive64x32767 compares current thresholds to
independent signed nearest projection. Native cycles exclude caller banking.
"""
from pathlib import Path
import hashlib,json,re,statistics,struct,subprocess
import numpy as np
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-bands'
OUT.mkdir(parents=True,exist_ok=True)
LCC=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
projection=(ROOT/'plugins/phobos/engine/include/source_projection.inc').read_text()
thresholds=np.array(list(map(int,re.findall(r'-?\d+',projection.split('[]={')[1].split('}')[0]))),dtype=np.int64).reshape(64,14)
geom=(ROOT/'plugins/phobos/engine/src/states/geometry.c').read_text()
loop=geom[geom.index('static uint8_t source_band_positive'):geom.index('/* Exact precompiled band boundaries')]
loop=loop.replace('source_band_positive','depth_loop_positive').replace('source_band_negative','depth_loop_negative')

def tree(name,positive):
 lines=['static uint8_t '+name+'(const int16_t *row,uint16_t depth) NAKED {',' row;depth;',' __asm']
 count=0
 def branch(lo,hi):
  nonlocal count
  lab=f'{61000+count:05d}$';count+=1
  if lo==hi:return lab,[lab+':',f'  ld a,#{lo+14 if positive else lo}','  ret']
  mid=(lo+hi)//2
  left,lcode=branch(lo,mid)
  right,rcode=branch(mid+1,hi)
  code=[lab+':',f'  ld hl,#{mid*2}','  add hl,de']
  if positive:code+=['  ld a,(hl+)','  sub c','  ld a,(hl)','  sbc b']
  else:code+=['  ld a,c','  sub (hl)','  inc hl','  ld a,b','  sbc (hl)']
  # Carry means search earlier range; carry-clear increments lower bound.
  code+=['  jp c,'+left,'  jp '+right]+lcode+rcode
  return lab,code
 _,code=branch(0,14)
 lines+=code+[' __endasm;','}']
 return '\n'.join(lines)+'\n'
new=tree('depth_tree_positive',True)+tree('depth_tree_negative',False)
(OUT/'tree.inc').write_text(new)
# Current table independently matches source pixel projection for every
# valid depth, not just sampled row boundaries.
depths=np.arange(1,32768,dtype=np.int64)
host=0
for ri,row in enumerate(thresholds):
 rel=ri-32;delta=41-rel*8;divisor=depths*3
 offset=(abs(delta*320)+divisor//2)//divisor
 if delta<0:offset=-offset
 pixels=np.clip(56+offset,0,112)
 expected=(pixels+2)>>2
 actual=14+np.sum(depths[:,None]<=row,axis=1) if rel<=5 else np.sum(depths[:,None]>=row,axis=1)
 assert np.array_equal(expected,actual),(rel,int(np.flatnonzero(expected!=actual)[0]))
 host+=len(depths)
header='#include <gb/gb.h>\n#include <gb/cgb.h>\n#include <stdint.h>\n#define NAKED __naked\n'+projection+loop+new
main='''
#define ROW (*(volatile uint8_t*)0xc120u)
#define DEPTH (*(volatile uint16_t*)0xc122u)
#define OLD (*(volatile uint8_t*)0xc126u)
#define NEW (*(volatile uint8_t*)0xc127u)
#define ERR (*(volatile uint16_t*)0xc128u)
#define COUNT (*(volatile uint16_t*)0xc12au)
static void test(uint8_t r,uint16_t depth){
 const int16_t *row=source_band_thresholds+(uint16_t)r*14u;
 ROW=r;DEPTH=depth;
 if(r<=37){OLD=14u+depth_loop_positive(row,depth);NEW=depth_tree_positive(row,depth);}
 else {OLD=depth_loop_negative(row,depth);NEW=depth_tree_negative(row,depth);}
 if(OLD!=NEW)++ERR;
 ++COUNT;
}
void main(void){uint8_t r,i;uint16_t t;
 __asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);
 ERR=0;COUNT=0;*(volatile uint8_t*)0xc110=113;
 for(r=0;r<64;++r){
  test(r,1);test(r,32767);test(r,288);test(r,512);test(r,4096);
  for(i=0;i<14;++i){t=source_band_thresholds[(uint16_t)r*14u+i];
   if(t>1)test(r,t-1);if(t>0)test(r,t);if(t<32767)test(r,t+1);
  }
 }
 *(volatile uint8_t*)0xc110=165;while(1){}
}
'''
source=OUT/'probe.c';source.write_text((header+main).replace('static uint8_t depth_', 'uint8_t depth_'));rom=OUT/'probe.gbc'
r=subprocess.run([LCC,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(source)],capture_output=True,text=True)
(OUT/'compile.log').write_text(r.stdout+r.stderr);assert r.returncode==0,r.stderr
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
active={};sites=set();costs={};failures=[];records=[]
def get16(p):return int.from_bytes(bytes(g.memory[p:p+2]),'little')
def done(_):
 if not active or g.register_file.SP!=active['sp']:return
 elapsed=g._cycles()-active['cycles'];name=active['name'];ri=g.memory[0xc120];d=get16(0xc122)
 row=thresholds[ri];expected=int(14+np.sum(d<=row))if ri<=37 else int(np.sum(d>=row))
 got=g.register_file.A
 if name=='depth_loop_positive':got+=14
 if got!=expected:failures.append(dict(name=name,row=ri,depth=d,want=expected,got=got))
 costs.setdefault(name,[]).append(elapsed)
 records.append(dict(name=name,row=ri,depth=d,cycles=elapsed,output=got))
 active.clear()
def entered(name):
 sp=g.register_file.SP;pc=get16(sp);site=(0,pc)
 if site not in sites:g.hook_register(*site,done,None);sites.add(site)
 assert not active
 active.update(name=name,sp=sp+2,cycles=g._cycles())
for name in ('depth_loop_positive','depth_loop_negative','depth_tree_positive','depth_tree_negative'):
 z=sy['_'+name];g.hook_register(z>>16,z&65535,entered,name)
for tick in range(10000):
 g.tick(60,False)
 if g.memory[0xc110]==165:break
else:raise AssertionError('timeout')
assert not failures,failures[:5]
assert get16(0xc128)==0
count=get16(0xc12a);assert len(records)==2*count
assert not active
# Probe scratch outside the original loop's AFE8 is not intentionally used;
# the generated tree itself touches no SRAM at all.
g.stop(save=False)
result=dict(status='PASS',source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),host_exhaustive_cases=host,native_cases=count,native_kernel_returns=len(records),failures=failures,
 stats={name:dict(calls=len(v),min=min(v),median=statistics.median(v),mean=statistics.mean(v),max=max(v))for name,v in costs.items()},
 scope='Loop and generated unrolled tree use identical current integer thresholds. Native threshold boundaries and clip extremes plus independent exhaustive analytic pixel projection on host. Kernel timing excludes caller banking, relative-height selection, renderer and publication.',
 records=records)
(OUT/'report.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items()if k!='records'},indent=2))
