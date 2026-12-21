"""Exact v49 Q256 endpoint-transform experiments; production is read-only.
Run using Chromatic's pyboy-venv Python, from any directory.
"""
from pathlib import Path
import collections, hashlib, json, re, statistics, struct, subprocess, time
from pyboy import PyBoy
R=Path(__file__).resolve().parents[3]
O=R/'build/optimization-lab/transform_tables'; O.mkdir(parents=True,exist_ok=True)
LCC=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
rom=R/'build/doom-source-bsp-v49.gbc'; raw=rom.read_bytes()
source=(R/'build/optimization-lab/baseline-relink/source_bsp.c').read_text()
math=(R/'plugins/phobos/engine/include/shore_math.inc').read_text()
trig=(R/'plugins/phobos/engine/include/source_trig.inc').read_text()
sin=list(map(int,re.findall(r'-?\d+',trig.split('[]={')[1].split('}')[0])))
assert len(sin)==256
for y in range(256):
 assert sin[(y+64)&255]==sin[(64-y)&255]
 assert sin[(y+128)&255]==-sin[y]
verts=list(struct.iter_unpack('<HH',raw[462*16384+16:462*16384+16+467*4]))
xs=sorted({x for x,y in verts});ys=sorted({y for x,y in verts});coords=xs+ys
assert (len(xs),len(ys),len(verts))==(150,122,467)
xi={x:i for i,x in enumerate(xs)};yi={y:i+len(xs)for i,y in enumerate(ys)}
index=[(xi[x],yi[y])for x,y in verts]
# All actual valid native coordinate cameras and vertices stay in signed16
# difference range. Also test extremal map bounding coordinates plus margins.
cameras=[(min(xs),min(ys)),((min(xs)+max(xs))//2,(min(ys)+max(ys))//2),(max(xs)+64,max(ys)+64)]
assert max(xs)<32768 and max(ys)<32768
hostcases=0
for yaw in range(256):
 cs,sn=sin[(yaw+64)&255],sin[yaw];bcs,bsn=sin[(yaw%64+64)&255],sin[yaw%64]
 for cx,cy in cameras:
  for x,y in verts:
   z=(x-cx)*cs+(y-cy)*sn;l=(y-cy)*cs-(x-cx)*sn
   bz=x*bcs+y*bsn;bl=y*bcs-x*bsn
   q=yaw//64
   rz,rl=((bz,bl),(bl,-bz),(-bz,-bl),(-bl,bz))[q]
   assert (rz-(cx*cs+cy*sn),rl-(cy*cs-cx*sn))==(z,l)
   assert (x*cs+y*sn-(cx*cs+cy*sn),y*cs-x*sn-(cy*cs-cx*sn))==(z,l)
   hostcases+=1

def arr(name,typ,data):return 'const '+typ+' '+name+'[]={'+','.join(map(str,data))+'};\n'
def pack24(v):
 assert -(1<<23)<=v<(1<<23)
 return bytes((v&255,v>>8&255,v>>16&255))
files=[]
# Quarter yaw vertex bases: each physical bank contains five complete yaw
# phases, six bytes per vertex. Data reads genuinely switch MBC5 banks.
for b in range(13):
 data=bytearray()
 for phase in range(b*5,min(64,b*5+5)):
  c,s=sin[phase+64],sin[phase]
  for x,y in verts:data+=pack24(x*c+y*s)+pack24(y*c-x*s)
 p=O/f'basis{b}.c';p.write_text('#pragma bank '+str(2+b)+'\n#include <stdint.h>\n'+arr('basis'+str(b),'uint8_t',data));files.append(p)
# Unique coordinate quarter-wave sin products: 65*3 bytes per coordinate.
# 84 complete coordinates per bank. X and Y share duplicate values only
# within their own axes here, matching the proposed272-entry scheme.
for b in range(4):
 data=b''.join(pack24(v*sin[p])for v in coords[b*84:(b+1)*84]for p in range(65))
 p=O/f'axis{b}.c';p.write_text('#pragma bank '+str(16+b)+'\n#include <stdint.h>\n'+arr('axis'+str(b),'uint8_t',data));files.append(p)
helpers=math[math.index('static int32_t shore_multiply16('):math.index('/* Multiply staged signed32')]
# Physical table bases linked at 4000 because each is alone in its bank.
# Verify that fact against the link symbols before running.
h='''#include <gb/gb.h>
#include <stdint.h>
#include <string.h>
#define NAKED __naked
'''+helpers+trig+'\n'+arr('vertices','uint16_t',[v for p in verts for v in p])+arr('indices','uint16_t',[v for p in index for v in p])+arr('coordinates','uint16_t',coords)+arr('axis_bank','uint8_t',[16+i//84 for i in range(272)])+arr('axis_addr','uint16_t',[0x4000+(i%84)*195 for i in range(272)])+'''
typedef struct{uint16_t id,x,y,cx,cy;uint8_t yaw;} Input;
#define IN ((Input *)0xc700)
#define OUTZ (*(int32_t *)0xc720)
#define OUTL (*(int32_t *)0xc724)
#define STATUS (*(volatile uint8_t *)0xc740)
#define VARIANT (*(volatile uint8_t *)0xc741)
#define P0 ((int32_t *)0xd000)
#define P1 ((int32_t *)0xd440)
#define VALID ((uint8_t *)0xd880)
static int16_t cs,sn;
static int32_t camz,caml;
static uint8_t quadrant,bank,si,ci,ss,csign;
static uint16_t base;
void base_prepare(void){cs=source_sin[(uint8_t)(IN->yaw+64)];sn=source_sin[IN->yaw];}
void camera_prepare(void){
 camz=shore_multiply16(IN->cx,cs)+shore_multiply16(IN->cy,sn);
 caml=shore_multiply16(IN->cy,cs)-shore_multiply16(IN->cx,sn);
}
void baseline(void){
 OUTZ=shore_multiply16((int16_t)(IN->x-IN->cx),cs)+shore_multiply16((int16_t)(IN->y-IN->cy),sn);
 OUTL=shore_multiply16((int16_t)(IN->y-IN->cy),cs)-shore_multiply16((int16_t)(IN->x-IN->cx),sn);
}
void camera_only(void){
 OUTZ=shore_multiply16(IN->x,cs)+shore_multiply16(IN->y,sn)-camz;
 OUTL=shore_multiply16(IN->y,cs)-shore_multiply16(IN->x,sn)-caml;
}
void shared_lazy_prepare(void){memset(VALID,0,272);}
void shared_eager_prepare(void){uint16_t i;for(i=0;i<272;++i){
 int16_t d=(int16_t)(coordinates[i]-(i<150?IN->cx:IN->cy));
 P0[i]=shore_multiply16(d,cs);P1[i]=shore_multiply16(d,sn);
}}
void shared_eager(void){uint16_t x=indices[IN->id*2],y=indices[IN->id*2+1];
 OUTZ=P0[x]+P1[y];OUTL=P0[y]-P1[x];
}
void shared_lazy(void){uint16_t x=indices[IN->id*2],y=indices[IN->id*2+1];
 if(!VALID[x]){P0[x]=shore_multiply16((int16_t)(IN->x-IN->cx),cs);P1[x]=shore_multiply16((int16_t)(IN->x-IN->cx),sn);VALID[x]=1;}
 if(!VALID[y]){P0[y]=shore_multiply16((int16_t)(IN->y-IN->cy),cs);P1[y]=shore_multiply16((int16_t)(IN->y-IN->cy),sn);VALID[y]=1;}
 OUTZ=P0[x]+P1[y];OUTL=P0[y]-P1[x];
}
static int32_t read24(const uint8_t *p){
 int32_t v=(int8_t)p[2];v=(v<<8)|p[1];return (v<<8)|p[0];
}
void basis_prepare(void){
 uint8_t phase=IN->yaw&63;quadrant=IN->yaw>>6;
 bank=2+phase/5;base=0x4000u+(uint16_t)(phase%5)*2802u;
}
void basis_banked(void){
 uint8_t saved=_current_bank;
 const uint8_t *p=(const uint8_t *)(base+IN->id*6);
 int32_t z,l;
 SWITCH_ROM(bank);z=read24(p);l=read24(p+3);SWITCH_ROM(saved);
 if(quadrant==1){int32_t t=z;z=l;l=-t;}
 else if(quadrant==2){z=-z;l=-l;}
 else if(quadrant==3){int32_t t=z;z=-l;l=t;}
 OUTZ=z-camz;OUTL=l-caml;
}
void axis_prepare(void){
 uint8_t a=IN->yaw&63;
 quadrant=IN->yaw>>6;
 si=(quadrant&1)?64-a:a;ci=(quadrant&1)?a:64-a;
 ss=(quadrant&2)!=0;csign=((quadrant+1)&2)!=0;
}
void axis_banked(void){
 uint16_t x=indices[IN->id*2],y=indices[IN->id*2+1];
 uint8_t saved=_current_bank;const uint8_t *p;
 int32_t xc,xs,yc,ys;
 SWITCH_ROM(axis_bank[x]);p=(const uint8_t *)axis_addr[x];
 xc=read24(p+(uint16_t)ci*3);xs=read24(p+(uint16_t)si*3);
 SWITCH_ROM(axis_bank[y]);p=(const uint8_t *)axis_addr[y];
 yc=read24(p+(uint16_t)ci*3);ys=read24(p+(uint16_t)si*3);
 SWITCH_ROM(saved);
 if(csign){xc=-xc;yc=-yc;}if(ss){xs=-xs;ys=-ys;}
 OUTZ=xc+ys-camz;OUTL=yc-xs-caml;
}
static const uint8_t yaws[]={0,1,16,31,32,48,63,64,95,127,128,191,192,255};
static const uint16_t cameras[]={CAMERAS};
void main(void){
 uint8_t yaw,camera,v;uint16_t i;
 __asm di
 ld sp,#0xcf80
 __endasm;
 DISPLAY_OFF;*(uint8_t *)0x0000=10;*(uint8_t *)0x4000=0;
 STATUS=1;
 for(camera=0;camera<2;++camera)for(yaw=0;yaw<14;++yaw){
  IN->cx=cameras[camera*2];IN->cy=cameras[camera*2+1];IN->yaw=yaws[yaw];
  base_prepare();camera_prepare();basis_prepare();axis_prepare();
  for(v=0;v<6;++v){VARIANT=v;
   if(v==2)shared_lazy_prepare();if(v==3)shared_eager_prepare();
   for(i=0;i<467;++i){IN->id=i;IN->x=vertices[i*2];IN->y=vertices[i*2+1];
    switch(v){case 0:baseline();break;case 1:camera_only();break;case 2:shared_lazy();break;
    case 3:shared_eager();break;case 4:basis_banked();break;case 5:axis_banked();break;}
   }
  }
 }
 STATUS=165;while(1){}
}
'''
h=h.replace('CAMERAS',','.join(str(v)for p in cameras[:2]for v in p))
(O/'native.c').write_text(h)
flags=['-Wa-l','-Wl-m','-Wl-j','-Wm-yt0x1b','-Wm-yo32','-Wm-ya4','-Wm-yC','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000']
started=time.monotonic()
subprocess.run([LCC,*flags,'-o',str(O/'native.gb'),str(O/'native.c'),*map(str,files)],check=True,cwd=O)
compiled=(O/'native.gb').read_bytes()
sig=bytes.fromhex('7aa8e680eaefafcb7a');mul_begin=compiled.index(sig);mul_end=compiled.index(bytes.fromhex('3e009a57c9'),mul_begin)+5
mul_blob=compiled[mul_begin:mul_end];assert len(mul_blob)==82
mul_hits=[];off=0
while (off:=raw.find(mul_blob,off))>=0:mul_hits.append(off);off+=1
assert mul_hits
syms={}
for line in (O/'native.noi').read_text().splitlines():
 m=re.match(r'DEF ([^ ]+) 0x([0-9A-Fa-f]+)',line)
 if m:syms[m[1]]=int(m[2],16)
for b in range(13):assert syms['_basis'+str(b)]==((b+2)<<16)|0x4000,(b,hex(syms['_basis'+str(b)]))
for b in range(4):assert syms['_axis'+str(b)]==((b+16)<<16)|0x4000
stats=collections.defaultdict(list);calls=collections.Counter();active={};sites=set();errors=[]
g=PyBoy(str(O/'native.gb'),window='null');g.set_emulation_speed(0)
def s32(p):return int.from_bytes(bytes(g.memory[p:p+4]),'little',signed=True)
def u16(p):return int.from_bytes(bytes(g.memory[p:p+2]),'little')
def leave(site):
 if not active or g.register_file.SP!=active['sp']:return
 name=active['name'];stats[name].append(g._cycles()-active['start']);calls[name]+=1
 if name in ('baseline','camera_only','shared_lazy','shared_eager','basis_banked','axis_banked'):
  x,y,cx,cy=(u16(p)for p in (0xc702,0xc704,0xc706,0xc708));yaw=g.memory[0xc70a]
  dx=((x-cx+32768)&65535)-32768;dy=((y-cy+32768)&65535)-32768
  c,s=sin[(yaw+64)&255],sin[yaw]
  want=(dx*c+dy*s,dy*c-dx*s);got=(s32(0xc720),s32(0xc724))
  if got!=want:
   errors.append(dict(name=name,id=u16(0xc700),yaw=yaw,camera=[cx,cy],got=got,want=want));raise AssertionError(errors[-1])
 active.clear()
def enter(name):
 sp=g.register_file.SP;pc=u16(sp);site=(0,pc)
 if site not in sites:g.hook_register(*site,leave,site);sites.add(site)
 assert not active,(active,name)
 active.update(name=name,sp=sp+2,start=g._cycles())
for name in ('baseline','camera_only','shared_lazy','shared_eager','basis_banked','axis_banked','base_prepare','camera_prepare','shared_lazy_prepare','shared_eager_prepare','basis_prepare','axis_prepare'):
 a=syms['_'+name];assert a<0x4000,(name,hex(a));g.hook_register(0,a,enter,name)
for i in range(12000):
 g.tick(60,False)
 if g.memory[0xc740]==165:break
else:raise AssertionError(('timeout',g.memory[0xc740],dict(calls)))
g.stop(save=False)
assert not errors,errors
assert all(calls[k]==467*28 for k in ('baseline','camera_only','shared_lazy','shared_eager','basis_banked','axis_banked')),calls
report={'status':'PASS','baseline_rom':str(rom),'baseline_sha256':hashlib.sha256(raw).hexdigest(),'release_flags':flags,'host_exact_cases':hostcases,'native_exact_transforms':sum(calls[k]for k in ('baseline','camera_only','shared_lazy','shared_eager','basis_banked','axis_banked')),'vertices':len(verts),'unique_x':len(xs),'unique_y':len(ys),'coordinate_ranges':{'x':[min(xs),max(xs)],'y':[min(ys),max(ys)]},'cameras':cameras,'cycles_unit':'Game Boy instruction T-cycles; interrupts and LCD off','kernel_cycles':{k:{'calls':len(v),'min':min(v),'mean':statistics.mean(v),'median':statistics.median(v),'max':max(v),'sum':sum(v)}for k,v in stats.items()},'rom_data_bytes':{'quarter_vertex_basis_s24':467*64*6,'quarter_vertex_basis_s32':467*64*8,'unique_axis_quarter_s24':272*65*3,'unique_axis_full_yaw_s24':272*256*3,'vertex_axis_indices_u8':467*2,'axis_metadata_for_current_probe':272*3},'runtime_cache_bytes':{'shared_eager':272*2*4,'shared_lazy':272*2*4+272},'elapsed_seconds':time.monotonic()-started,'notes':['Camera subtraction is exact only when signed16 endpoint-camera differences do not wrap; all Hangar coordinate bounds plus64-margin and chosen cameras satisfy it.','ROM table loads really select MBC5 banks and restore the previous bank; tables below bank256 avoid atomic upper-bank copy costs, which production must add.','All467 vertices transformed each pose; rendering normally visits only a subset, so eager/shared amortization is not whole-engine FPS.','Shared lookup uses uint16 coordinate indices in this first probe; u8 source metadata could save ROM and a few lookup cycles.','Quarter basis and shared tables preserve Q256 products exactly; no screen division is changed.']}
for k in ('baseline','camera_only','shared_lazy','shared_eager','basis_banked','axis_banked'):
 prep={'baseline':'base_prepare','camera_only':'camera_prepare','shared_lazy':'shared_lazy_prepare','shared_eager':'shared_eager_prepare','basis_banked':'basis_prepare','axis_banked':'axis_prepare'}[k]
 total=sum(stats[k])+sum(stats[prep])
 if k in ('basis_banked','axis_banked'):total+=sum(stats['camera_prepare'])
 report['kernel_cycles'][k]['per_full_467_vertex_pose_with_own_preparation']=total/28
(O/'report.json').write_text(json.dumps(report,indent=2));(O/'identity.json').write_text(json.dumps({'source_bsp_sha256':hashlib.sha256(source.encode()).hexdigest(),'shore_math_sha256':hashlib.sha256(math.encode()).hexdigest(),'trig_sha256':hashlib.sha256(trig.encode()).hexdigest(),'harness_sha256':hashlib.sha256(h.encode()).hexdigest(),'literal_multiply16_machine_code_bytes':len(mul_blob),'literal_multiply16_native_offset':mul_begin,'literal_multiply16_shipping_rom_offsets':mul_hits},indent=2))
print(json.dumps(report,indent=2))
