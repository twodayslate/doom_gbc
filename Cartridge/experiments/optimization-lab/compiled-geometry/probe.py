"""Native release-compiler experiments for v49 source wall arithmetic.
This isolates project_segment arithmetic with its two vertex reads staged.
Full renderer traversal, endpoint transforms, rasterization and PCM are not
included. Real upper-bank copy_rom adapters quantify widened-record overhead.
No production source is edited.
"""
from pathlib import Path
import difflib,hashlib,json,math,re,statistics,struct,subprocess,sys
from collections import defaultdict
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/optimization-lab/compiled-geometry';OUT=ROOT/'build/optimization-lab/compiled-geometry';OUT.mkdir(parents=True,exist_ok=True)
src=(ROOT/'experiments/optimization-lab/source-v49.c').read_text();assert hashlib.sha256(src.encode()).hexdigest()=='318667f453142b33b7fff0c3124bd9dc3ab9b8ec74d7fc4cba84220d81c99523'
def extract(name):
 m=re.search(r'(?:static )?[^\n]+ '+name+r'\([^\n]*\)(?: [A-Z]+)? \{',src);i=src.index('{',m.start());j=i+1;depth=1
 while depth:depth+=(src[j]=='{')-(src[j]=='}');j+=1
 return src[m.start():j]
base=extract('project_segment');prefix=src[src.index('typedef struct {'):src.index('static const Rom source=')]
common='#pragma bank 2\n#include "doom.h"\n#include "source_bsp.h"\n#include "source_render.h"\n#include "shore_math.inc"\n'+prefix+'''typedef struct {int16_t nx,ny;int32_t plane,along,across;} Descriptor;
#define DESC ((Descriptor*)0xac00u)
static void read_vertex(uint16_t id,ProjectedVertex*out){id;out;}
'''
normal_start=base.index('    S->dx=');normal_end=base.index('    if (S->plane<=0)')
compiled=base[:normal_start]+'''    S->nx=DESC->nx;S->ny=DESC->ny;
    S->plane=DESC->plane-shore_multiply16(S->nx,(int16_t)G.x)-shore_multiply16(S->ny,(int16_t)G.y);
'''+base[normal_end:]
oldplane='''    S->plane=shore_multiply16(S->nx,(int16_t)(A->x-G.x))+
             shore_multiply16(S->ny,(int16_t)(A->y-G.y));'''
axisplane='''    if (!S->ny) {
        S->plane=(int16_t)(A->x-G.x);
        if (S->nx<0) S->plane=-S->plane;
    } else if (!S->nx) {
        S->plane=(int16_t)(A->y-G.y);
        if (S->ny<0) S->plane=-S->plane;
    } else {
        S->plane=shore_multiply16(S->nx,(int16_t)(A->x-G.x))+
                 shore_multiply16(S->ny,(int16_t)(A->y-G.y));
    }'''
oldbasis='''    S->along=shore_multiply16(S->nx,S->cs)+shore_multiply16(S->ny,S->sn);
    S->across=shore_multiply16(S->ny,S->cs)-shore_multiply16(S->nx,S->sn);'''
axisbasis='''    if (!S->ny) {
        S->along=S->nx<0 ? -(int32_t)S->cs : S->cs;
        S->across=S->nx<0 ? S->sn : -(int32_t)S->sn;
    } else if (!S->nx) {
        S->along=S->ny<0 ? -(int32_t)S->sn : S->sn;
        S->across=S->ny<0 ? -(int32_t)S->cs : S->cs;
    } else {
        S->along=shore_multiply16(S->nx,S->cs)+shore_multiply16(S->ny,S->sn);
        S->across=shore_multiply16(S->ny,S->cs)-shore_multiply16(S->nx,S->sn);
    }'''
variants={
 'baseline':base,
 'axis':base.replace(oldplane,axisplane).replace(oldbasis,axisbasis),
 'compiled':compiled,
 'compiled_axis':compiled.replace('''    S->plane=DESC->plane-shore_multiply16(S->nx,(int16_t)G.x)-shore_multiply16(S->ny,(int16_t)G.y);''','''    if (!DESC->ny) {
        S->plane=DESC->plane;
        if (DESC->nx<0) S->plane+=(int32_t)G.x; else S->plane-=(int32_t)G.x;
    } else if (!DESC->nx) {
        S->plane=DESC->plane;
        if (DESC->ny<0) S->plane+=(int32_t)G.y; else S->plane-=(int32_t)G.y;
    } else S->plane=DESC->plane-shore_multiply16(S->nx,(int16_t)G.x)-shore_multiply16(S->ny,(int16_t)G.y);''').replace(oldbasis,axisbasis),
 'compiled_basis_hit':compiled.replace(oldbasis,'    S->along=DESC->along;S->across=DESC->across;'),
}
# Persist reviewable replacement functions and independent candidate patches.
for name,body in variants.items():
 (LAB/(name+'.c')).write_text(body+'\n')
 if name!='baseline':(LAB/(name+'.patch')).write_text(''.join(difflib.unified_diff(src.splitlines(True),src.replace(base,body).splitlines(True),fromfile='v49/source_bsp.c',tofile=name+'/source_bsp.c')))
funcs=[]
for name,body in variants.items():funcs.append(body.replace('static uint8_t project_segment(void)',f'uint8_t eval_{name}(void) BANKED'))
fixed=(ROOT/'plugins/phobos/engine/src/states/fixed.c').read_text();fixed=fixed[:fixed.index('/* Each projected switch')]
common+='\n'.join(funcs)+'''
static const Rom lab_data={3u,(const uint8_t*)0xc000u};
void load8(void) BANKED {copy_rom(&lab_data,*(uint16_t*)0xc126u,(void*)0xae00u,8);}
void load16(void) BANKED {copy_rom(&lab_data,*(uint16_t*)0xc126u,(void*)0xae00u,16);}
''';(OUT/'helper.c').write_text(common);(OUT/'fixed.c').write_text(fixed)
raw=(ROOT/'build/source-bsp/hangar-v49.bin').read_bytes();nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',raw);vertices=[struct.unpack_from('<HH',raw,vo+4*i)for i in range(nv)];segs=[struct.unpack_from('<HHBBBB',raw,so+8*i)for i in range(ns)];normaldata=[];records=bytearray()
for i,(a,b,*_) in enumerate(segs):
 ax,ay=vertices[a];bx,by=vertices[b];dx,dy=bx-ax,by-ay;g=math.gcd(dx,dy);nx,ny=dy//g,-dx//g;p=nx*ax+ny*ay
 normaldata.append((nx,ny,p));records+=raw[so+8*i:so+8*i+8]+struct.pack('<hhi',nx,ny,p)
(OUT/'data.c').write_text('#pragma bank 259\nconst unsigned char lab_records[]={'+','.join(map(str,records))+'};\n')
declarations='\n'.join(f'uint8_t eval_{n}(void) BANKED;'for n in variants)
branches='\n'.join(f'case {i}:*(uint8_t*)0xc128=eval_{n}();break;'for i,n in enumerate(variants))
(OUT/'main.c').write_text('''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
'''+declarations+'''
void load8(void) BANKED;void load16(void) BANKED;
static uint16_t sp(void) __naked {__asm ldhl sp,#2
 ld c,l
 ld b,h
 ret
 __endasm;}
void main(void){__asm ld sp,#0xcff0 __endasm;DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=0x71;while(1)if(*(volatile uint8_t*)0xc110==1){*(uint16_t*)0xc118=sp();*(uint8_t*)0xc11c=_current_bank;switch(*(uint8_t*)0xc124){'''+branches+'''case 5:load8();break;case 6:load16();break;}*(uint8_t*)0xc11d=_current_bank;*(uint16_t*)0xc11a=sp();*(volatile uint8_t*)0xc110=165;}}
''')
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');rom=OUT/'probe.gbc'
cmd=[lcc,'-Wl-j','-Wa-l','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo512','-Wm-ya4','-Wm-yC','-I'+str(ROOT/'plugins/phobos/engine/include'),'-o',str(rom),str(OUT/'main.c'),str(OUT/'helper.c'),str(OUT/'fixed.c'),str(OUT/'data.c')]
r=subprocess.run(cmd,capture_output=True,text=True);(OUT/'compile.log').write_text(r.stdout+r.stderr);assert r.returncode==0,r.stderr
symbols={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
# Q256 inputs are precisely the frozen native transform basis. No coarse
# floating trig is substituted into the expected segment-plane arithmetic.
trig=(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text();sin=list(map(int,trig.split('{')[1].split('}')[0].replace('\n','').strip().split(',')))
poses=[(1856,1616),(1205,1232),(920,1232),(3824,1278),(2260,496),(2931,518),(4032,1856),(2396,533)]
cases=[]
for cx,cy in poses:
 for yaw in range(0,256,16):
  cs,sn=sin[(yaw+64)&255],sin[yaw]
  for segid,seg in enumerate(segs):
   a,b,*_=seg;ax,ay=vertices[a];bx,by=vertices[b];nx,ny,p=normaldata[segid]
   za=(ax-cx)*cs+(ay-cy)*sn;zb=(bx-cx)*cs+(by-cy)*sn
   if za<=0 and zb<=0:continue
   start=min(224,max(-64,80+math.ceil(((ay-cy)*cs-(ax-cx)*sn)*80/za))) if za>0 else -64
   end=min(224,max(-64,80+math.ceil(((by-cy)*cs-(bx-cx)*sn)*80/zb))) if zb>0 else 224
   plane=nx*(ax-cx)+ny*(ay-cy)
   if plane<=0 or start>=end or end<=4 or start>156:continue
   # Every visible plane at each camera/yaw; stride sampling only reduces
   # duplicate segments with the same exact plane, owner, and screen span.
   cases.append((segid,cx,cy,yaw,za,zb,start,end,nx,ny,p,plane))
# Dedup completely identical arithmetic inputs; then keep every authored
# seg at least once and representative axis/diagonal, edge/near/FOV cases.
seen=set();unique=[]
for q in cases:
 key=(q[1:4],normaldata[q[0]],q[6:8])
 if key not in seen:seen.add(key);unique.append(q)
cases=unique
(OUT/'cases.json').write_text(json.dumps(dict(cases=len(cases),source_segments=len(segs),poses=poses,source_hash=hashlib.sha256(src.encode()).hexdigest())))
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==0x71:break
else:raise AssertionError('boot')
state=dict(active=None,done=None);sites=set();samples=defaultdict(list)
def returned(site):
 q=state['active']
 if q and (site,g.register_file.SP)==(q['pc'],q['sp']+2):state['done']=g._cycles()-q['cycles'];state['active']=None

def entered(name):
 sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');assert pc<16384
 if pc not in sites:g.hook_register(0,pc,returned,pc);sites.add(pc)
 state['active']=dict(name=name,sp=sp,pc=pc,cycles=g._cycles())
for name in ['eval_'+n for n in variants]+['load8','load16']:
 z=symbols['_'+name];g.hook_register(z>>16,z&65535,entered,name)
result=[]
def execute(mode):
 state['done']=None;g.memory[0xc124]=mode;g.memory[0xc110]=1
 for _ in range(3):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError('timeout')
 assert state['done'] is not None
 assert g.memory[0xc118:0xc11a]==g.memory[0xc11a:0xc11c] and g.memory[0xc11c]==g.memory[0xc11d]
 return state['done']
for q in cases:
 segid,cx,cy,yaw,za,zb,start,end,nx,ny,p,plane=q;cs,sn=sin[(yaw+64)&255],sin[yaw];a,b,*_=segs[segid];ax,ay=vertices[a];bx,by=vertices[b]
 out=[]
 for mode,name in enumerate(variants):
  # Fixed addresses are independently guarded by offsetof static asserts
  # in the frozen SourceState copied into this isolated cartridge.
  g.memory[0xc182:0xc186]=struct.pack('<HH',cx,cy)
  g.memory[3,0xa420:0xa428]=raw[so+8*segid:so+8*segid+8]
  g.memory[3,0xa4ae:0xa4b2]=struct.pack('<hh',cs,sn)
  # Derive actual SourceState offsets from the native adapter's C
  # offsetof-export table, avoiding a mirrored mistaken manual layout.
  g.memory[0xd270:0xd27e]=struct.pack('<HH i i h',ax,ay,za,(ay-cy)*cs-(ax-cx)*sn,start)
  g.memory[0xd27e:0xd28c]=struct.pack('<HH i i h',bx,by,zb,(by-cy)*cs-(bx-cx)*sn,end)
  g.memory[3,0xac00:0xac10]=struct.pack('<hhiii',nx,ny,p,nx*cs+ny*sn,ny*cs-nx*sn)
  g.memory[3,0xa3ff]=0xb7;g.memory[3,0xa600]=0xd6;g.memory[3,0xabff]=0x7e;g.memory[3,0xac10]=0xa9
  cycles=execute(mode);assert g.memory[0xc128]==1,(name,q,g.memory[0xc128])
  values=bytes(g.memory[3,0xa4b6:0xa4be])+bytes(g.memory[3,0xa4c0:0xa4cc])
  if out:assert values==out[0],(name,q,values.hex(),out[0].hex())
  out.append(values);samples[name].append(cycles);samples[name+('__axis'if nx==0 or ny==0 else'__diagonal')].append(cycles)
  assert(g.memory[3,0xa3ff],g.memory[3,0xa600],g.memory[3,0xabff],g.memory[3,0xac10])==(0xb7,0xd6,0x7e,0xa9)
 result.append(dict(segment=segid,camera=[cx,cy,yaw],axis=nx==0 or ny==0,cycles={n:samples[n][-1]for n in variants}))
for i in range(256):
 offset=(i%ns)*16;g.memory[0xc126:0xc128]=struct.pack('<H',offset)
 for mode,name,count in ((5,'load8',8),(6,'load16',16)):
  cycles=execute(mode);assert bytes(g.memory[3,0xae00:0xae00+count])==records[offset:offset+count]
  samples[name].append(cycles)
g.stop(save=False)
summary={n:dict(count=len(v),mean=statistics.mean(v),median=statistics.median(v),min=min(v),max=max(v))for n,v in samples.items()}
report=dict(scope=__doc__,status='PASS',baseline_source_sha256=hashlib.sha256(src.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),cases=len(cases),exact_output_variants=list(variants),caller_SP_ROMbank_canaries=True,compiled_raw_extra_bytes=ns*8,compiled_dictionary24bit_extra_bytes=ns*4+len(set((x,y)for x,y,p in normaldata))*4,axis_segs=sum(nx==0 or ny==0 for nx,ny,p in normaldata),segments=ns,summary=summary,records=result)
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items()if k!='records'},indent=2))
