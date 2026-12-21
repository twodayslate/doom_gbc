"""Independent native fused opaque-painter proof; no production edits.

Exhaustive valid clip/near-plane tuples plus orthogonal floor-row/column/
shade/depth coverage. Compares full560byte canvas and adjacent canaries,
source-state footprint and scratch bounds against original C paint order.
"""
from pathlib import Path
import hashlib,json,re,statistics,struct,subprocess,time
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-opaque-proof';OUT.mkdir(parents=True,exist_ok=True)
frozen=(ROOT/'build/optimization-lab/round2/depth-bands/source-v50.c').read_text()
fill=frozen[frozen.index('static void source_fill'):frozen.index('static void solid')]
helper=(ROOT/'experiments/optimization-lab/round2/opaque_native.inc').read_text().replace('static void source_paint_opaque','void source_paint_opaque')
rows=(ROOT/'plugins/phobos/engine/include/source_floor_rows.inc').read_text().replace('static const uint8_t source_floor_rows','const uint8_t source_floor_rows')
source='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define NAKED __naked
typedef struct {uint8_t a[0x74];uint8_t col;uint8_t b[0xb8-0x75];int16_t dy;uint8_t c[0xc2-0xba];uint16_t depth;uint8_t d[0xd8-0xc4];uint8_t nc,nf;uint8_t e[2];uint8_t lo,hi,shade;}SourceState;
#define S ((SourceState*)0xa400u)
#define CANVAS ((uint8_t*)0xa800u)
'''+rows+fill+helper+'''
static uint8_t minimum(uint8_t a,uint8_t b){return a<b?a:b;}
static uint8_t maximum(uint8_t a,uint8_t b){return a>b?a:b;}
static void solid(uint8_t first,uint8_t end,uint8_t ink){if(first<end)source_fill(CANVAS+(uint16_t)S->col*28u+first,((uint16_t)ink<<8)|(end-first));}
static void floor_span(uint8_t first,uint8_t end){
 int16_t relative=*(int16_t*)0xc120;
 if(relative< -32)relative=-32;if(relative>31)relative=31;
 if(first<end)memcpy(CANVAS+(uint16_t)S->col*28u+first,source_floor_rows+(uint16_t)(relative+32)*32u+first,end-first);
}
void old_paint(void){
 solid(S->lo,minimum(S->hi,S->nc),0);
 floor_span(maximum(S->lo,S->nf),S->hi);
 S->shade=5u-*(uint8_t*)0xa427;if(S->depth>=288u)--S->shade;
 solid(maximum(S->lo,S->nc),minimum(S->hi,S->nf),S->shade);
}
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 if(*(uint8_t*)0xc127)old_paint();else source_paint_opaque();
 *(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(source);rom=OUT/'probe.gbc'
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout+p.stderr
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
rowbase=sy['_source_floor_rows']&65535
far=[3,1,-1,-4,-6,-9,-11,-13,-16,-18,-21,-23,-25,-28]
dark=[4,3,2,0,-1,-2,-3,-4,-6,-7,-8,-9,-10,-12]
mid=[4,4,3,3,2,1,1,0,0,-1,-2,-2,-3,-3]
def ink(relative,band):
 if band<14 or relative>=6:return 7
 j=band-14
 return 7 if relative<=far[j]else 1 if relative<=dark[j]else 0 if relative<=mid[j]else 2
# Python formatting leaves literal integer return tokens fixed below.
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
# Independently verify every physical row byte used by the proof.
for r in range(-32,32):
 assert bytes(g.memory[rowbase+(r+32)*32:rowbase+(r+32)*32+28])==bytes(ink(r,b)for b in range(28))
times={0:[],1:[]};hooks=[];ret=[];active={};groups={};digest=hashlib.sha256();minsp=65535

def entered(mode):
 def cb(_):
  global minsp
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');assert not active
  active.update(mode=mode,sp=sp,cycles=g._cycles());minsp=min(minsp,sp)
  def done(_):
   assert active['mode']==mode and g.register_file.SP==active['sp']+2
   times[mode].append(g._cycles()-active['cycles']);active.clear()
  site=(0,pc);g.hook_register(*site,done,None);ret.append(site)
 return cb
for mode,name in[(0,'source_paint_opaque'),(1,'old_paint')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,entered(mode),None);hooks.append(site)
initial=bytes((i*17+3)&7 for i in range(560))
canvas_before=bytes([0xd7]*16)+initial+bytes([0x79]*16)
scratch_before=bytes([0xa5]*32)
def cases():
 i=0
 for lo in range(29):
  for hi in range(lo,29):
   for nc in range(29):
    for nf in range(nc,29):
     yield 'exhaustive_clips',(lo,hi,nc,nf,0,i%20,0,287)
     i+=1
 for relative in range(-34,34):
  for col in range(20):
   for axis in[0,1]:
    for depth in[1,287,288,32767]:
     yield'floor_rows_columns',(0,28,0,0,relative,col,axis,depth)
     yield'wall_shade_columns',(0,28,0,28,relative,col,axis,depth)
 for relative in range(-34,34):
  for lo in range(29):
   for hi in range(lo,29):
    yield'floor_all_span_lengths',(lo,hi,0,lo,relative,(lo+hi)%20,(lo^hi)&1,[1,287,288,32767][hi%4])
started=time.monotonic();total=0
for group,args in cases():
 lo,hi,nc,nf,relative,col,axis,depth=args
 r=min(31,max(-32,relative));shade=5-axis-(depth>=288)
 expected=bytearray(initial);off=col*28
 expected[off+lo:off+min(hi,nc)]=bytes([0])*max(0,min(hi,nc)-lo)
 first=max(lo,nf)
 if first<hi:expected[off+first:off+hi]=bytes(ink(r,b)for b in range(first,hi))
 first,end=max(lo,nc),min(hi,nf)
 if first<end:expected[off+first:off+end]=bytes([shade])*(end-first)
 state=bytearray([0xa5]*256);state[0x27]=axis;state[0x74]=col
 struct.pack_into('<H',state,0xb8,rowbase+(r+32)*32);struct.pack_into('<H',state,0xc2,depth)
 state[0xd8]=nc;state[0xd9]=nf;state[0xdc]=lo;state[0xdd]=hi
 want_state=bytearray(state);want_state[0xde]=shade
 for mode in[0,1]:
  g.memory[3,0xa400:0xa500]=list(state);g.memory[3,0xa7f0:0xaa40]=list(canvas_before)
  g.memory[3,0xaf20:0xaf40]=list(scratch_before);g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
  g.memory[0xc120:0xc122]=list(struct.pack('<h',relative));g.memory[0xc127]=mode;g.memory[0xc110]=1
  oldcount=len(times[mode])
  for _ in range(10):
   g.tick(1,False)
   if g.memory[0xc110]==165:break
  else:raise AssertionError(('timeout',mode,args))
  assert len(times[mode])==oldcount+1 and not active
  after=bytes(g.memory[3,0xa7f0:0xaa40]);assert after==bytes([0xd7]*16)+expected+bytes([0x79]*16),('canvas',mode,args)
  assert bytes(g.memory[3,0xa400:0xa500])==want_state,('source state',mode,args)
  assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
  scratch=bytes(g.memory[3,0xaf20:0xaf40]);assert scratch[:16]==scratch_before[:16] and scratch[22:]==scratch_before[22:],('scratch',mode,args)
  g.hook_deregister(*ret.pop())
 groups[group]=groups.get(group,0)+1;digest.update(struct.pack('<BBBBhBBH',*args));total+=1
 if total%20000==0:print(json.dumps(dict(progress=total,seconds=time.monotonic()-started)),flush=True)
for site in hooks:g.hook_deregister(*site)
g.stop(save=False)
report=dict(status='PASS',scope=__doc__,helper_sha256=hashlib.sha256((ROOT/'experiments/optimization-lab/round2/opaque_native.inc').read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),native_cases=total,native_returns=sum(map(len,times.values())),groups=groups,input_sequence_sha256=digest.hexdigest(),row_bytes_independently_checked=64*28,
 stats={str(mode):dict(calls=len(v),median=statistics.median(v),mean=statistics.mean(v),total=sum(v),min=min(v),max=max(v))for mode,v in times.items()},
 canvas560_and_adjacent_canaries_preserved=True,SP_preserved=True,source_state_footprint_preserved_except_shade=True,scratch_preserved_outside_AF30_AF35=True,
 scope_limits=['All189,225 valid(lo,hi,nc,nf) clipping combinations are native checked, with column cycling.','Relative height−34..33, all20columns, both axes and all4depth thresholds are checked orthogonally on all-floor/all-wall spans.','Every(lo,hi) floor span is checked at every relative height, with column/shade cycling; not the entire Cartesian product of all parameters.','Kernel C comparator follows original clipping/order and generated fill but caller supplies live relative floor height. No full FPS or PCM claims; timer/LCD disabled.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
