"""Diagnostic only: BANKED transform helpers in verified FF tail255:6500.
No production allocator reservation or official build is implied.
"""
from pathlib import Path
import hashlib,json,re,struct,subprocess,sys
R=Path(__file__).resolve().parents[3];O=R/'build/optimization-lab/transform_tables';L=R/'experiments/optimization-lab/transform_tables';BIN=Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin'
BASE=R/'build/doom-source-bsp-v49.gbc';raw=BASE.read_bytes();noi=Path(str(BASE)+'.debug/symbols.noi').read_text();symbols={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) 0x(\w+)$',noi,re.M)}
src=(R/'build/optimization-lab/baseline-relink/source_bsp.c').read_text();assert hashlib.sha256(src.encode()).hexdigest()=='318667f453142b33b7fff0c3124bd9dc3ab9b8ec74d7fc4cba84220d81c99523'
verts=list(struct.iter_unpack('<HH',raw[462*16384+16:462*16384+16+467*4]));xs=sorted({x for x,y in verts});ys=sorted({y for x,y in verts});coords=xs+ys;xi={x:i for i,x in enumerate(xs)};yi={y:i+150 for i,y in enumerate(ys)}
sin=list(map(int,re.findall(r'-?\d+',(R/'plugins/phobos/engine/include/source_trig.inc').read_text().split('[]={')[1].split('}')[0])))
a=src.index('    out->z=shore_multiply16',src.index('static void read_vertex'));b=src.index('    if (out->z>0)',a)
prototypes='void lab_prepare(void) BANKED;\nvoid lab_transform(uint16_t id,ProjectedVertex *out) BANKED;\n'
main=src[:a]+'    lab_transform(id,out);\n'+src[b:]
main=main.replace('static const Rom source=',prototypes+'static const Rom source=')
main=main.replace('    /* Locate the original leaf independently','    lab_prepare();\n    /* Locate the original leaf independently')
prefix='#pragma bank 255\n#include "doom.h"\n#include "source_bsp.h"\n#include "source_render.h"\n#include "shore_math.inc"\n'+src[src.index('typedef struct {'):src.index('static const Rom source=')]
prefix+='''typedef struct{int32_t camz,caml,xc,xs,yc,ys,temp;uint8_t si,ci,ss,csign,phase,q;} Lab;
#define LAB ((Lab *)0xa600u)
typedef char LabStateSeparation[(sizeof(SourceState)<=512u)?1:-1];
'''
prepare='''void lab_prepare(void) BANKED{
 LAB->camz=shore_multiply16(G.x,S->cs)+shore_multiply16(G.y,S->sn);
 LAB->caml=shore_multiply16(G.y,S->cs)-shore_multiply16(G.x,S->sn);
'''

def compile_link(text,out,name,start,extras=None):
 out.mkdir(parents=True,exist_ok=True);c=out/(name+'.c');c.write_text(text)
 cmd=[BIN/'lcc','-c','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(R/'plugins/phobos/engine/include'),'-o',out/(name+'.o'),c]
 p=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,cwd=R);(out/(name+'-compile.log')).write_text(p.stdout+p.stderr);assert p.returncode==0,(out/(name+'-compile.log')).read_text()
 sym=(out/(name+'.sym')).read_text();externs=re.findall(r'^\s+(\S+)\s+\*+ GX',sym,re.M);sy=dict(symbols);sy.update(extras or {})
 assert all(x in sy for x in externs),[x for x in externs if x not in sy]
 args=['-mj','-i '+str(out/(name+'.ihx')),'-b _CODE_255 = '+hex(start)]+['-g '+x+' = '+hex(sy[x]&65535)for x in externs]+[str(out/(name+'.o')),'-e'];lk=out/(name+'.lk');lk.write_text('\n'.join(args)+'\n')
 p=subprocess.run([str(BIN/'sdldgb'),'-nf',str(lk)],capture_output=True,text=True);(out/(name+'-link.log')).write_text(p.stdout+p.stderr);assert p.returncode==0,(out/(name+'-link.log')).read_text()
 data={};upper=0
 for line in (out/(name+'.ihx')).read_text().splitlines():
  z=bytes.fromhex(line[1:]);assert sum(z)%256==0;n=z[0];at=int.from_bytes(z[1:3],'big');kind=z[3]
  if kind==0:
   for j,v in enumerate(z[4:4+n]):data[upper+at+j]=v
  elif kind==4:upper=int.from_bytes(z[4:6],'big')<<16
 assert min(data)>=start and max(data)<0x8000,(name,hex(max(data)))
 linked={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) 0x(\w+)$',(out/(name+'.noi')).read_text(),re.M)}
 return data,linked

def variant(name,helper,payloads,metadata):
 if len(sys.argv)>1 and name not in sys.argv[1:]:return
 out=O/name;helperdata,hsy=compile_link(helper,out,'helper',0x6500)
 assert raw[255*16384+0x2500:256*16384]==b'\xff'*(0x8000-0x6500)
 extras={k:(255<<16)|hsy[k]for k in ('_lab_prepare','_lab_transform')};extras.update(b_lab_prepare=255,b_lab_transform=255)
 data,msy=compile_link(main,out,'source_bsp',0x4000,extras)
 assert max(data)<0x5b04,hex(max(data))
 r=bytearray(raw)
 for at,v in helperdata.items():r[255*16384+at-0x4000]=v
 for at,v in data.items():r[247*16384+at-0x4000]=v
 for bank,payload in payloads.items():
  assert len(payload)<=16384 and raw[bank*16384:(bank+1)*16384]==b'\xff'*16384
  r[bank*16384:bank*16384+len(payload)]=payload
 old=symbols['_render_source_bsp']&65535;new=msy['_render_source_bsp'];triple=bytes((0x1e,247,0x21,old&255,old>>8));replacement=bytes((0x1e,247,0x21,new&255,new>>8));sites=[];at=0
 while True:
  at=r.find(triple,at)
  if at<0:break
  if at//16384!=247:sites.append(at);r[at:at+5]=replacement
  at+=5
 assert len(sites)==1
 r[0x14e:0x150]=b'\0\0';r[0x14e:0x150]=(sum(r)&65535).to_bytes(2,'big');rom=out/'diagnostic.gbc';rom.write_bytes(r)
 dbg=Path(str(rom)+'.debug');dbg.mkdir(exist_ok=True);s=re.sub(r'^DEF _render_source_bsp 0x\w+$','DEF _render_source_bsp '+hex((247<<16)|new),noi,flags=re.M)
 s+='\n'+'\n'.join('DEF '+k+' '+hex(v)for k,v in extras.items()if k.startswith('_lab'));(dbg/'symbols.noi').write_text(s)
 report=dict(kind='diagnostic BANKED helper+table injection; NOT official build',baseline_sha256=hashlib.sha256(raw).hexdigest(),sha256=hashlib.sha256(r).hexdigest(),main_code_bytes=len(data),helper_code_bytes=len(helperdata),helper_reserved='bank255:6500..'+hex(max(helperdata))+'; baseline bytes allFF; experimental only',scratch='SRAM3 A600..A627; SourceState sizeof<=512; existing vertex cache unchanged',table_banks={str(k):len(v)for k,v in payloads.items()},rom=str(rom),metadata=metadata)
 (out/'identity.json').write_text(json.dumps(report,indent=2));(L/(name+'-helper.c')).write_text(helper);(L/(name+'-source.c')).write_text(main);print(json.dumps(report),flush=True)

helper=prefix+prepare+''' }\nvoid lab_transform(uint16_t id,ProjectedVertex*out) BANKED{id;
 out->z=shore_multiply16(out->x,S->cs)+shore_multiply16(out->y,S->sn)-LAB->camz;
 out->l=shore_multiply16(out->y,S->cs)-shore_multiply16(out->x,S->sn)-LAB->caml;
}\n'''
variant('camera-only-full',helper,{},dict(scope='all Hangar yaws',data_bytes=0))

index=bytes(i for x,y in verts for i in (xi[x],yi[y]-150));tables='static const uint8_t axis_index[]={'+','.join(map(str,index))+'};\nstatic const Rom axis_rom[]={'+','.join('{'+str(241+i//84)+'u,(const uint8_t *)'+hex(0xc000+i%84*195)+'u}'for i in range(272))+'};\n'
helper=prefix+tables+prepare+''' LAB->si=G.yaw&63u;LAB->ci=64u-LAB->si;
 if(G.yaw&64u){uint8_t t=LAB->si;LAB->si=LAB->ci;LAB->ci=t;}
 LAB->ss=(G.yaw&128u)!=0;LAB->csign=((uint8_t)(G.yaw+64u)&128u)!=0;
}
void lab_transform(uint16_t id,ProjectedVertex*out) BANKED{
 LAB->xc=LAB->xs=LAB->yc=LAB->ys=0;
 copy_rom(axis_rom+axis_index[id*2u],(uint16_t)LAB->ci*3u,&LAB->xc,3u);
 copy_rom(axis_rom+axis_index[id*2u],(uint16_t)LAB->si*3u,&LAB->xs,3u);
 copy_rom(axis_rom+150u+axis_index[id*2u+1u],(uint16_t)LAB->ci*3u,&LAB->yc,3u);
 copy_rom(axis_rom+150u+axis_index[id*2u+1u],(uint16_t)LAB->si*3u,&LAB->ys,3u);
 if(LAB->csign){LAB->xc=-LAB->xc;LAB->yc=-LAB->yc;}
 if(LAB->ss){LAB->xs=-LAB->xs;LAB->ys=-LAB->ys;}
 out->z=LAB->xc+LAB->ys-LAB->camz;out->l=LAB->yc-LAB->xs-LAB->caml;
}
'''
payloads={497+b:b''.join((v*sin[p]).to_bytes(3,'little')for v in coords[b*84:(b+1)*84]for p in range(65))for b in range(4)}
variant('axis-quarter-rom-full',helper,payloads,dict(scope='all256 Hangar yaws',data_bytes=sum(map(len,payloads.values()))))

phases=sorted({yaw%64 for yaw in (64,220,129,61,128,128,28,0,0)});ptrs=[]
for phase in range(64):
 if phase not in phases:ptrs.append('{0u,(const uint8_t *)0u}')
 else:
  i=phases.index(phase);ptrs.append('{'+str(241+i//4)+'u,(const uint8_t *)'+hex(0xc000+(i%4)*467*8)+'u}')
tables='static const Rom basis_rom[]={'+','.join(ptrs)+'};\n'
helper=prefix+tables+prepare+''' LAB->phase=G.yaw&63u;LAB->q=G.yaw>>6;
}
void lab_transform(uint16_t id,ProjectedVertex*out) BANKED{
 if(!basis_rom[LAB->phase].bank){
  out->z=shore_multiply16((int16_t)(out->x-G.x),S->cs)+shore_multiply16((int16_t)(out->y-G.y),S->sn);
  out->l=shore_multiply16((int16_t)(out->y-G.y),S->cs)-shore_multiply16((int16_t)(out->x-G.x),S->sn);
 }else{
  copy_rom(basis_rom+LAB->phase,id*8u,&out->z,8u);
  if(LAB->q==1u){LAB->temp=out->z;out->z=out->l;out->l=-LAB->temp;}
  else if(LAB->q==2u){out->z=-out->z;out->l=-out->l;}
  else if(LAB->q==3u){LAB->temp=out->z;out->z=-out->l;out->l=LAB->temp;}
  out->z-=LAB->camz;out->l-=LAB->caml;
 }
}
'''
payloads={}
for i,p in enumerate(phases):payloads.setdefault(497+i//4,bytearray()).extend(b''.join(struct.pack('<ii',x*sin[p+64]+y*sin[p],y*sin[p+64]-x*sin[p])for x,y in verts))
variant('basis-quarter-rom-fixture-full',helper,payloads,dict(scope='fixture-selected phases; exact baseline fallback at other yaws',phases=phases,data_bytes=sum(map(len,payloads.values())),all64_phase_data_bytes=239104))

# First-octant paired32 products: two8B upper copies rather than four3B.
index=bytes(i for x,y in verts for i in (xi[x],yi[y]-150))
tables='static const uint8_t axis_index[]={'+','.join(map(str,index))+'};\nstatic const Rom pair_rom[]={'+','.join('{'+str(241+i//62)+'u,(const uint8_t *)'+hex(0xc000+i%62*264)+'u}'for i in range(272))+'};\n'
helper=prefix+tables+prepare+""" LAB->phase=G.yaw&63u;LAB->q=G.yaw>>6;
 LAB->ss=LAB->phase>32u;
 if(LAB->ss)LAB->phase=64u-LAB->phase;
}
void lab_transform(uint16_t id,ProjectedVertex*out) BANKED{
 copy_rom(pair_rom+axis_index[id*2u],(uint16_t)LAB->phase*8u,&LAB->xc,8u);
 copy_rom(pair_rom+150u+axis_index[id*2u+1u],(uint16_t)LAB->phase*8u,&LAB->yc,8u);
 if(LAB->ss){LAB->temp=LAB->xc;LAB->xc=LAB->xs;LAB->xs=LAB->temp;
             LAB->temp=LAB->yc;LAB->yc=LAB->ys;LAB->ys=LAB->temp;}
 out->z=LAB->xc+LAB->ys;out->l=LAB->yc-LAB->xs;
 if(LAB->q==1u){LAB->temp=out->z;out->z=out->l;out->l=-LAB->temp;}
 else if(LAB->q==2u){out->z=-out->z;out->l=-out->l;}
 else if(LAB->q==3u){LAB->temp=out->z;out->z=-out->l;out->l=LAB->temp;}
 out->z-=LAB->camz;out->l-=LAB->caml;
}
"""
payloads={497+b:b''.join(struct.pack('<ii',v*sin[phase+64],v*sin[phase])for v in coords[b*62:(b+1)*62]for phase in range(33))for b in range(5)}
variant('axis-octant-paired32-full',helper,payloads,dict(scope='all256 Hangar yaws;33 paired first-octant products',data_bytes=sum(map(len,payloads.values()))))
