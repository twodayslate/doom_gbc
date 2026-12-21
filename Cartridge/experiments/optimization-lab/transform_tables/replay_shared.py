"""Replay actual native v49 vertex-first-use sequences through the release kernels.
Measures sparse frames, not artificial all467-vertex amortization.
"""
from pathlib import Path
import collections,json,re,statistics,subprocess,sys
from pyboy import PyBoy
R=Path(__file__).resolve().parents[3];O=R/'build/optimization-lab/transform_tables';sys.path.insert(0,str(R/'tests'))
from test_episode_consistency import Mission,Wad
raw=(R/'build/doom-source-bsp-v49.gbc').read_bytes();m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1)
records=json.loads((O/'actual-visits.json').read_text())['records'];ids=[];cases=[]
for r in records:
 x,y,yaw=r['pose'];cases.append((x-m.ox,m.oy-y,yaw,len(ids),len(r['ids'])));ids+=r['ids']
c=(O/'native.c').read_text();c=c[:c.index('static const uint8_t yaws')]
c+='static const uint16_t poses[]={'+','.join(str(v)for p in cases for v in p)+'};\n'
c+='static const uint16_t visited[]={'+','.join(map(str,ids))+'};\n'
c+='''void main(void){uint8_t p,v;uint16_t i,j,end;
 __asm di
 ld sp,#0xcf80
 __endasm;
 DISPLAY_OFF;*(uint8_t *)0x0000=10;*(uint8_t *)0x4000=0;STATUS=1;
 for(p=0;p<9;++p){*(uint8_t *)0xc70b=p;
  IN->cx=poses[p*5];IN->cy=poses[p*5+1];IN->yaw=poses[p*5+2];
  base_prepare();
  for(v=0;v<3;++v){VARIANT=v;
   if(v==1)shared_lazy_prepare();if(v==2)shared_eager_prepare();
   j=poses[p*5+3];end=j+poses[p*5+4];
   for(;j<end;++j){i=visited[j];IN->id=i;IN->x=vertices[i*2];IN->y=vertices[i*2+1];
    if(v==0)baseline();else if(v==1)shared_lazy();else shared_eager();
   }
  }
 }
 STATUS=165;while(1){}
}
'''
(O/'sparse.c').write_text(c)
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
subprocess.run([lcc,'-Wa-l','-Wl-m','-Wl-j','-Wm-yt0x1b','-Wm-yo4','-Wm-ya4','-Wm-yC','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-o',str(O/'sparse.gb'),str(O/'sparse.c')],check=True,cwd=O)
sy={n:int(v,16)for n,v in re.findall(r'^DEF (\S+) 0x(\w+)$',(O/'sparse.noi').read_text(),re.M)}
sin=list(map(int,re.findall(r'-?\d+',(R/'plugins/phobos/engine/include/source_trig.inc').read_text().split('[]={')[1].split('}')[0])))
g=PyBoy(str(O/'sparse.gb'),window='null');g.set_emulation_speed(0);state={};sites=set();cycles=collections.defaultdict(lambda:collections.defaultdict(list));errs=[]
def u16(p):return int.from_bytes(bytes(g.memory[p:p+2]),'little')
def s32(p):return int.from_bytes(bytes(g.memory[p:p+4]),'little',signed=True)
def leave(_):
 if not state or g.register_file.SP!=state['sp']:return
 name=state['name'];pose=g.memory[0xc70b];cycles[pose][name].append(g._cycles()-state['start'])
 if name in ('baseline','shared_lazy','shared_eager'):
  x,y,cx,cy=[u16(p)for p in (0xc702,0xc704,0xc706,0xc708)];yaw=g.memory[0xc70a];c,s=sin[(yaw+64)&255],sin[yaw]
  want=((x-cx)*c+(y-cy)*s,(y-cy)*c-(x-cx)*s);got=s32(0xc720),s32(0xc724)
  if got!=want:errs.append(dict(name=name,pose=pose,want=want,got=got))
 state.clear()
def enter(name):
 sp=g.register_file.SP;pc=u16(sp)
 if pc not in sites:g.hook_register(0,pc,leave,None);sites.add(pc)
 state.update(name=name,sp=sp+2,start=g._cycles())
for name in ('baseline','shared_lazy','shared_eager','shared_lazy_prepare','shared_eager_prepare'):
 a=sy['_'+name];assert a<16384;g.hook_register(0,a,enter,name)
for i in range(1000):
 g.tick(60,False)
 if g.memory[0xc740]==165:break
else:raise AssertionError('timeout')
assert not errs,errs
g.stop(save=False)
report=[]
for i,r in enumerate(records):
 cc=cycles[i];assert len(cc['baseline'])==len(cc['shared_lazy'])==len(cc['shared_eager'])==len(r['ids'])
 b=sum(cc['baseline']);lazy=sum(cc['shared_lazy'])+sum(cc['shared_lazy_prepare']);eager=sum(cc['shared_eager'])+sum(cc['shared_eager_prepare'])
 report.append(dict(name=r['name'],pose=cases[i][:3],unique_vertices=len(r['ids']),baseline_cycles=b,lazy_cycles=lazy,eager_cycles=eager,lazy_speed_gain_percent=100*(b/lazy-1),eager_speed_gain_percent=100*(b/eager-1)))
summary=dict(status='PASS',native_exact_transforms=sum(len(r['ids'])for r in records)*3,records=report,pooled_lazy_speed_gain_percent=100*(sum(r['baseline_cycles']for r in report)/sum(r['lazy_cycles']for r in report)-1),pooled_eager_speed_gain_percent=100*(sum(r['baseline_cycles']for r in report)/sum(r['eager_cycles']for r in report)-1),note='Transform kernel+validity/eager initialization only. Runtime shared product2176B/lazy flags272B are not allocated in production and RAM bank/I/O overhead would be additional. Source read first-use sequences were measured from9 actual officialv49 draws.')
(O/'sparse-report.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
