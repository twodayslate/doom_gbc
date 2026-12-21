"""Native span/floor/direct-tile and interpolation kernels; not whole-game FPS.

Uses release GBDK, actual SRAM and target CPU cycles. Inputs cover every
reachable shade-table relative height and odd/even half-tile span boundaries.
Direct tile output performs read-modify-write; canvas output gets packed
separately so the total costs can be compared fairly.
"""
from pathlib import Path
import hashlib,json,random,re,struct,subprocess,sys
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'build/optimization-lab/drawing-kernels';OUT.mkdir(parents=True,exist_ok=True)
LCC=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
far=[3,1,-1,-4,-6,-9,-11,-13,-16,-18,-21,-23,-25,-28];dark=[4,3,2,0,-1,-2,-3,-4,-6,-7,-8,-9,-10,-12];mid=[4,4,3,3,2,1,1,0,0,-1,-2,-2,-3,-3]
def ink(r,b):
 if b<14 or r>=6:return 7
 j=b-14;return 7 if r<=far[j] else 1 if r<=dark[j] else 0 if r<=mid[j] else 2
rows=[ink(r,b) if b<28 else 7 for r in range(-32,32)for b in range(32)]
helper='''#include <gb/gb.h>
#include <stdint.h>
#include <string.h>
#define NAKED __naked
#include "shore_divide.inc"
#define CANVAS ((uint8_t *)0xa800u)
'''
helper+='static const int8_t far_floor[14]={'+','.join(map(str,far))+'};\nstatic const int8_t dark_floor[14]={'+','.join(map(str,dark))+'};\nstatic const int8_t mid_floor[14]={'+','.join(map(str,mid))+'};\n'
helper+='static const uint8_t rows[2048]={'+','.join(map(str,rows))+'};\n'
helper+='''
void old_floor(void) {
 uint8_t first=*(uint8_t*)0xc120,end=*(uint8_t*)0xc121;
 int16_t relative=*(int16_t*)0xc122;
 uint8_t *dst=CANVAS+first;
 if(relative< -32)relative=-32;if(relative>31)relative=31;
 for(;first<end;++first){uint8_t ink=7;if(first>=14 && relative<6){uint8_t row=first-14;
 ink=relative<=far_floor[row]?7:relative<=dark_floor[row]?1:relative<=mid_floor[row]?0:2;}*dst++=ink;}
}
void row_floor(void) {
 uint8_t first=*(uint8_t*)0xc120,end=*(uint8_t*)0xc121;
 int16_t relative=*(int16_t*)0xc122;
 if(relative< -32)relative=-32;if(relative>31)relative=31;
 if(first<end)memcpy(CANVAS+first,rows+(uint16_t)(relative+32)*32u+first,end-first);
}
void direct_floor(void) {
 uint8_t first=*(uint8_t*)0xc120,end=*(uint8_t*)0xc121;
 int16_t relative=*(int16_t*)0xc122;
 if(relative< -32)relative=-32;if(relative>31)relative=31;
 const uint8_t *src=rows+(uint16_t)(relative+32)*32u+first;
 for(;first<end;++first){uint8_t *tile=(uint8_t*)0xa900u+(first>>1);uint8_t v=*src++;
 if(first&1)*tile=(*tile&56u)|v;else *tile=(*tile&7u)|(v<<3);}
}
void pack(void){for(uint8_t i=0;i<14;++i)((uint8_t*)0xa900)[i]=(CANVAS[i*2]<<3)|CANVAS[i*2+1];}
void edge_step(void){int16_t value=*(int16_t*)0xc130,step=*(int16_t*)0xc132;for(uint8_t i=0;i<20;++i){((int16_t*)0xaa00)[i]=value;value+=step;}}
void edge_divide(void){int32_t value=*(int32_t*)0xc130,step=*(int32_t*)0xc134,numerator=*(int32_t*)0xc138;for(uint8_t i=0;i<20;++i){*(int32_t*)0xaf20=numerator;*(int32_t*)0xaf24=value;((int16_t*)0xaa00)[i]=(int16_t)shore_divide();value+=step;}}
void main(void){__asm ld sp,#0xcff0 __endasm;DISPLAY_OFF;ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){switch(*(uint8_t*)0xc124){case 0:old_floor();break;case 1:row_floor();break;case 2:direct_floor();break;case 3:pack();break;case 4:edge_step();break;case 5:edge_divide();break;}*(volatile uint8_t*)0xc110=165;}}
'''
source=OUT/'probe.c';source.write_text(helper);rom=OUT/'probe.gbc'
r=subprocess.run([LCC,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(source)],capture_output=True,text=True)
(OUT/'compile.log').write_text(r.stdout+r.stderr);assert r.returncode==0,r.stderr
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(300):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
timing={};begun={}
def enter(name):begun[name]=g._cycles()
# Public symbols come from this exact standalone build.
def call(mode,name):
 g.memory[0xc124]=mode;g.memory[0xc110]=1
 # Return-site hooks track exact function work, excluding command polling.
 times=[];z=sy['_'+name];ret=None
 def entry(_):
  nonlocal ret
  begun[name]=g._cycles();sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');ret=(0 if pc<16384 else z>>16,pc)
  def done(_):times.append(g._cycles()-begun[name])
  g.hook_register(*ret,done,None)
 g.hook_register(z>>16,z&65535,entry,None)
 for _ in range(30):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',mode))
 assert len(times)==1,(name,times)
 g.hook_deregister(*ret);g.hook_deregister(z>>16,z&65535)
 return times[0]
records=[];rng=random.Random(0xd3);cases=[]
for relative in range(-34,34):
 for first,end in [(0,28),(0,0),(1,27),(13,28),(14,28),(15,16),(27,28),(rng.randrange(28),28)]:cases.append((relative,first,end))
for relative,first,end in cases:
 g.memory[0xc120:0xc124]=list(bytes([first,end])+struct.pack('<h',relative));outputs=[];costs=[]
 for mode,name in enumerate(['old_floor','row_floor','direct_floor']):
  g.memory[3,0xa800:0xa81c]=[3]*28;g.memory[3,0xa900:0xa90e]=[27]*14
  costs.append(call(mode,name));outputs.append(bytes(g.memory[3,0xa800:0xa81c])if mode<2 else bytes(g.memory[3,0xa900:0xa90e]))
 expected=bytes(ink(min(31,max(-32,relative)),b)if first<=b<end else 3 for b in range(28))
 assert outputs[0]==outputs[1]==expected,(relative,first,end,outputs)
 packed=bytes((expected[b*2]<<3)|expected[b*2+1]for b in range(14))
 assert outputs[2]==packed,(relative,first,end,'direct')
 records.append(dict(relative=relative,first=first,end=end,old=costs[0],row=costs[1],direct=costs[2]))
pack_cost=call(3,'pack')
g.memory[0xc130:0xc140]=list(struct.pack('<4i',1000,7,2000000,0))
divide_cost=call(5,'edge_divide');g.memory[0xc130:0xc134]=list(struct.pack('<2h',1000,7));step_cost=call(4,'edge_step')
g.stop(save=False)
import statistics
nonempty=[r for r in records if r['end']>r['first']]
report=dict(scope=__doc__,status='PASS',native_cases=len(cases),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
 median_nonempty_cycles={k:statistics.median(r[k]for r in nonempty)for k in ['old','row','direct']},
 pack14_C_cycles=pack_cost,edge_20_add_only_cycles=step_cost,edge_20_source_assembly_divisions_cycles=divide_cost,
 caveats=['Interpolation kernel excludes setup, clipping, shade and required terminal depth; not a renderer FPS result.','Direct packed floor writes checked odd/even spans; general direct tile output still must handle all other spans.'],records=records)
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items()if k!='records'},indent=2))
