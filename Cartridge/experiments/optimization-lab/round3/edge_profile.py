"""Exact rational edge native CPU phase probe; no ROM/source mutation.
Fixed-camera forced redraw, actual sound enabled, actor-free.  Phase inclusive
costs overlap; exclusive costs are charged to the deepest hooked function.
"""
from pathlib import Path
import argparse,collections,hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests')]
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors,finish_pages
p=argparse.ArgumentParser();p.add_argument('--rom',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--draws',type=int,default=4);p.add_argument('--listing-prefix',default='source-v50');p.add_argument('--geometry-prefix',default='geometry-v49');p.add_argument('--pcm-stress',action='store_true');p.add_argument('--pcm-voices',type=int,default=3);p.add_argument('--boundary-stress',action='store_true');a=p.parse_args()
raw=a.rom.read_bytes();symbols={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)}
local={k:int(v,16)for k,v in re.findall(r'^\s*8\s+_(\w+)\s+(\w+)\s+[GR]+', (ROOT/('build/optimization-lab/'+a.listing_prefix+'.sym')).read_text(),re.M)}
render=symbols['_render_source_bsp'];bank=render>>16;base=(render&65535)-local['render_source_bsp']
functions=('source_side','read_vertex','floor_span','project_segment','paint_segment','shore_divide','shore_multiply16','release_workspace','shore_scale','source_depth','solid','minimum','maximum','source_fill','source_multiply16','read_compiled_plane','source_ray_depth','source_ray_valid','edge_basis','edge_prepare','edge_advance','edge_multiply')
# Every private hook is authenticated against the actual module listing.
listing=(ROOT/('build/optimization-lab/'+a.listing_prefix+'.lst')).read_text().splitlines();checks={}
for name in functions:
 offset=local[name];found=False
 for row in listing:
  m=re.match(r'\s*([0-9A-F]{8})\s+([0-9A-F]{2}(?:\s+[0-9A-F]{2})*)(?:\s+\[|\s+\d)',row)
  if m and offset<=int(m[1],16)<offset+8:
   prefix=bytes.fromhex(m[2]);delta=int(m[1],16)-offset;actual=bytes(raw[bank*16384+base+offset+delta-16384:bank*16384+base+offset+delta-16384+len(prefix)])
   assert actual==prefix,(name,hex(base+offset),prefix.hex(),actual.hex());checks[name]=dict(offset=delta,prefix=prefix.hex());found=True;break
 assert found,name
# Geometry's private search entries are authenticated from their own module.
gname='geometry_source_band' if '_geometry_source_band' in symbols else 'geometry_source_project'
geopublic=symbols['_'+gname];geobank=geopublic>>16
geolocal={k:int(v,16) for k,v in re.findall(r'^\s*8\s+_(\w+)\s+(\w+)\s+[GR]+',(ROOT/('build/source-bsp/'+a.geometry_prefix+'.sym')).read_text(),re.M)}
geobase=(geopublic&65535)-geolocal[gname]
geofunctions=[n for n in ('source_project_multiply','source_band_positive','source_band_negative') if n in geolocal]
geolisting=(ROOT/('build/source-bsp/'+a.geometry_prefix+'.lst')).read_text().splitlines()
for name in geofunctions:
 offset=geolocal[name]
 for row in geolisting:
  m=re.match(r'\s*([0-9A-F]{8})\s+([0-9A-F]{2}(?:\s+[0-9A-F]{2})*)(?:\s+\[|\s+\d)',row)
  if m and offset<=int(m[1],16)<offset+8:
   prefix=bytes.fromhex(m[2]);delta=int(m[1],16)-offset;at=geobank*16384+geobase+offset+delta-16384
   assert raw[at:at+len(prefix)]==prefix,(name,hex(geobase+offset));checks[name]=dict(offset=delta,prefix=prefix.hex());break
 else:raise AssertionError(name)
op3={1,8,17,33,49,194,195,196,202,204,205,210,212,218,220,234,250}
op2={6,14,16,22,24,30,32,38,40,46,48,54,56,62,203,198,206,214,222,224,230,232,238,240,246,248,254}
def decode(start,end,code):
 pc=start
 while pc<end:
  op=code[pc-start];width=3 if op in op3 else 2 if op in op2 else 1
  assert pc+width<=end,(pc,width,end)
  yield pc,op,width
  pc+=width
kernel=symbols['_pcm_kernel']&65535;kend=symbols['_fill_win_rect']&65535
extended_at=449*16384+4096
trampoline=bytes.fromhex('ea0020c3007c3ec1ea0020c9')
end=raw.find(trampoline,extended_at,450*16384)
assert end>=extended_at
extended_end=0x4000+end-449*16384+len(trampoline)
assert raw[extended_at:extended_at+5]==bytes.fromhex('d5e51600fa')
stack_sites=set()
for physical,start,stop in ((0,kernel,kend),(449,0x5000,extended_end)):
 at=physical*16384+start-(16384 if physical else 0);code=raw[at:at+stop-start]
 for pc,op,width in decode(start,stop,code):
  if op in (0xc5,0xd5,0xe5,0xf5):stack_sites.add((physical,pc+width))
  if op in (0xcd,0xc4,0xcc,0xd4,0xdc):
   target=int.from_bytes(code[pc-start+1:pc-start+3],'little')
   if target<16384:stack_sites.add((0,target))
   elif 0x4000<=target<0x8000:stack_sites.add((physical,target))
# The extended trampoline CALL's native return is a live stack minimum in WRAM.
stack_sites.add((0,0xce80))
records=[]
cases=[('entrance-fixed',1056,-3616,64,(),'fixed'),('entrance-right',1056,-3616,64,(),'right'),('computer-fixed',2131,-2518,220,(),'fixed'),('computer-right',2131,-2518,220,(),'right'),('basic-hangar-69',3232,-3856,129,(),'fixed'),('basic-hangar-0',1596,-2533,61,(),'fixed')]
if a.boundary_stress:cases.append(('stairs-boundary',134,-3264,128,(),'fixed'))
for scene,x,y,yaw,opened,route in cases:
 m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);g=cam.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g);finish_pages(g)
 active=[];pending={};sites=set();inclusive=collections.Counter();exclusive=collections.Counter();counts=collections.Counter();samples=collections.defaultdict(list);state=dict(start=None,last=None,enabled=True,done=0,minsp=65535,success=[],entry=[],pcm_samples=0,pcm_extended=0,pcm_minsp=65535,protected=None,failures=[],source_active=False,pcm_sites=collections.Counter(),pcm_active_flags=0)
 def accrue():
  now=g._cycles();exclusive[active[-1]['name'] if active else 'unattributed']+=now-state['last'];state['last']=now;return now
 def returned(site):
  if not state['enabled']:return
  sp=g.register_file.SP;key=(*site,sp);items=pending.pop(key,[])
  if not items:return
  now=accrue()
  for q in items:
   d=now-q['start'];inclusive[q['name']]+=d;samples[q['name']].append(d)
   if q in active:active.remove(q)
   if q['name']=='render_source_bsp':
    state['success'].append(g.register_file.A);state['source_active']=False
    nowmem=bytes(g.memory[0xce90:0xcecc])
    if nowmem!=state['protected']:state['failures'].append(dict(kind='protected-memory',indices=[i for i,(x,y)in enumerate(zip(nowmem,state['protected']))if x!=y]))
   if q['name']=='draw_performance':
    state['done']+=1
    if state['done']>=a.draws:state.update(stop=now,enabled=False)
 def entered(name):
  if not state['enabled']:return
  if state['start'] is None:
   if name!='draw_performance':return
   state['start']=state['last']=g._cycles()
  if name=='render_source_bsp':
   state['source_active']=True;state['protected']=bytes(g.memory[0xce90:0xcecc])
   if a.pcm_stress:
    import struct
    sys.path.insert(0,str(ROOT/'tools'))
    from doom_sounds import encode
    clip=encode(Wad('/tmp/doom-sprite-splicing/doom1.wad').data['DSBAREXP']);found=raw.find(clip,0x400000);assert found>=0
    physical=found//16384;pointer=0x4000+found%16384
    for voiceid,addr,gain in ((1,0xcd00,0xce50),(2,0xcd08,0xce51),(3,0xce10,0xce52))[:a.pcm_voices]:
     descriptor=struct.pack('<BHHBBB',physical&255,pointer,len(clip)//16,voiceid,64,g.memory[0xcd0f])
     g.memory[addr]=0;g.memory[addr+1:addr+8]=descriptor[1:];g.memory[gain]=4;g.memory[addr]=descriptor[0]
    g.memory[0xce58]=1
  sp=g.register_file.SP;state['minsp']=min(state['minsp'],sp);pc=int.from_bytes(g.memory[sp:sp+2],'little');returnbank=0 if pc<16384 else g.memory[symbols['__current_bank']&65535]
  key=(returnbank,pc,sp+(3 if name in ('floor_span','solid') else 6 if name=='__mullong' else 2));site=(returnbank,pc)
  if site not in sites:g.hook_register(*site,returned,site);sites.add(site)
  now=accrue();q=dict(name=name,start=now);active.append(q);pending.setdefault(key,[]).append(q);counts[name]+=1
 for name in ('draw_performance','render_source_bsp',gname,'geometry_source_pack','geometry_column'):
  z=symbols['_'+name];g.hook_register(z>>16,z&65535,entered,name)
 for name in functions:g.hook_register(bank,base+local[name],entered,name)
 for name in geofunctions:g.hook_register(geobank,geobase+geolocal[name],entered,name)
 z=symbols['__mullong'];g.hook_register(z>>16,z&65535,entered,'__mullong')
 def pcm_sample(site):
  if state['source_active']:
   state['pcm_samples']+=1;state['pcm_sites'][f'{site[0]}:{site[1]:04x}']+=1;state['pcm_active_flags']+=bool(g.memory[0xce58]);state['pcm_minsp']=min(state['pcm_minsp'],g.register_file.SP)
   state['pcm_extended']+=site[0]==449
 for site in sorted(stack_sites):
  if site not in sites:g.hook_register(*site,pcm_sample,site);sites.add(site)
 if route=='right':g.button_press('right')
 for refresh in range(10000):
  if route=='fixed':g.memory[0xc1a6]=1
  g.tick(1,False)
  if not state['enabled']:break
 else:raise AssertionError(('draw timeout',scene,state['done']))
 if route=='right':g.button_release('right')
 assert position(g)==(x-m.ox,m.oy-y)
 if route=='fixed':assert g.memory[0xc197]==yaw
 elapsed=state['stop']-state['start'];assert sum(exclusive.values())==elapsed
 phases=[dict(name=n,calls=counts[n],completed=len(samples[n]),inclusive_cycles=inclusive[n],exclusive_cycles=exclusive[n],exclusive_percent=100*exclusive[n]/elapsed,sample_cycles=samples[n]if n in ('draw_performance','render_source_bsp')else None)for n in sorted(set(counts)|set(exclusive),key=lambda n:-exclusive[n])]
 r=dict(scene=scene,pose=[x,y,yaw],route=route,end_yaw=g.memory[0xc197],draws=state['done'],source_returns=state['success'],min_hook_SP=state['minsp'],pcm_stress=a.pcm_stress,pcm_voices=a.pcm_voices if a.pcm_stress else None,pcm_stack_samples=state['pcm_samples'],pcm_stack_site_counts=dict(state['pcm_sites']),pcm_active_flag_samples=state['pcm_active_flags'],pcm_extended_samples=state['pcm_extended'],pcm_min_SP=state['pcm_minsp'],protected_memory_failures=state['failures'],phases=phases,readiness=cam.last_readiness);records.append(r);print(json.dumps(r),flush=True);g.stop(save=False)
 a.output.write_text(json.dumps(dict(rom=str(a.rom),sha256=hashlib.sha256(raw).hexdigest(),method=__doc__,private_bank=bank,private_base=base,geometry_bank=geobank,geometry_base=geobase,pcm_stack_sites=len(stack_sites),authenticated_prefixes=checks,records=records),indent=2)+'\n')
