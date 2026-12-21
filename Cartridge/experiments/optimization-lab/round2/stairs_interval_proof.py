"""Native pre-traversal owner/count equivalence, balanced call and SRAM bounds.

Runs the old independent-ray and new interval helpers through their real BANKED
calls. Hooks observe the caller immediately before/after each call. Canary
writes affect only unused private diagnostic SRAM, never renderer state.
"""
from pathlib import Path
import collections, hashlib, json, random, re, sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'tests'))
from test_episode_consistency import Camera,Mission,Wad,position
O=ROOT/'build/optimization-lab/round2/stairs/interval';O.mkdir(parents=True,exist_ok=True)
base=json.loads((O.parent/'boundary-seed.json').read_text())['records']
fixtures=[r['pose']for r in base]
fixtures += [[1056,-3616,64],[2131,-2518,220],[3232,-3856,129],[1596,-2533,61],[405,-3232,128],[120,-3232,128],[3024,-3278,28],[1460,-2496,0]]
rng=random.Random(0x5eed)
for i in range(128):
 x,y,_=base[rng.randrange(len(base))]['pose'];fixtures.append([x+rng.choice([-1,0,1]),y+rng.choice([-1,0,1]),rng.randrange(256)])
def run(rom):
 raw=rom.read_bytes();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(rom)+'.debug/symbols.noi').read_text(),re.M)}
 bank=sy['_render_source_bsp']>>16;entry=sy['_lab_seed_owners']&65535
 pattern=bytes([0x1e,sy['_lab_seed_owners']>>16,0x21,entry&255,entry>>8,0xcd]);chunk=raw[bank*16384:(bank+1)*16384];assert chunk.count(pattern)==1
 before=0x4000+chunk.index(pattern);after=before+8
 m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);rows=[]
 for x,y,yaw in fixtures:
  g=cam.view(x-m.ox,m.oy-y,yaw,1,geometry=True,hidden=range(m.objects));state={}
  def enter(_):
   if 'done'in state:return
   state.update(start=g._cycles(),sp=g.register_file.SP,input=bytes(g.memory[3,0xa4b2:0xa4b6]),camera=position(g),yaw=g.memory[0xc197])
   for addr,val in [(0xa5ff,0xa7),(0xa6d0,0x68),(0xa7ff,0x3c)]:g.memory[3,addr]=val
  def leave(_):
   if 'start'not in state or 'done'in state:return
   state.update(done=True,cycles=g._cycles()-state['start'],owners=list(g.memory[3,0xa49e:0xa4b2]),counts=list(g.memory[3,0xa4df:0xa5df]),result=g.register_file.A,balanced_stack=state['sp']==g.register_file.SP,input_unchanged=state['input']==bytes(g.memory[3,0xa4b2:0xa4b6]),camera_unchanged=state['camera']==position(g)and state['yaw']==g.memory[0xc197],canaries=[g.memory[3,a]for a in [0xa5ff,0xa6d0,0xa7ff]])
  g.hook_register(bank,before,enter,None);g.hook_register(bank,after,leave,None);g.memory[0xc1a6]=1
  try:
   for refresh in range(1500):
    g.tick(1,False)
    if state.get('done'):break
   else:raise AssertionError(('timeout',x,y,yaw,state))
  finally:g.hook_deregister(bank,before);g.hook_deregister(bank,after)
  assert state['result']==1 and state['balanced_stack']and state['input_unchanged']and state['camera_unchanged']and state['canaries']==[0xa7,0x68,0x3c],state
  assert collections.Counter(state['owners'])=={i:n for i,n in enumerate(state['counts'])if n}
  rows.append(dict(pose=[x,y,yaw],owners=state['owners'],counts=state['counts'],cycles=state['cycles'],balanced_stack=True,inputs_unchanged=True,canaries=state['canaries']))
 cam.gb.stop(save=False)
 return dict(rom=str(rom),sha256=hashlib.sha256(raw).hexdigest(),records=rows)
a=run(O.parent/'seed/diagnostic.gbc');b=run(O/'diagnostic.gbc')
diffs=[i for i,(x,y)in enumerate(zip(a['records'],b['records']))if x['owners']!=y['owners']or x['counts']!=y['counts']]
result=dict(method=__doc__,native_cases_per_rom=len(fixtures),native_calls_total=2*len(fixtures),owner_or_count_differences=diffs,before=a,after=b)
(O/'owner-proof.json').write_text(json.dumps(result,indent=2)+'\n');assert not diffs,diffs
ratios=[y['cycles']/x['cycles']for x,y in zip(a['records'],b['records'])]
print(json.dumps(dict(native_cases_per_rom=len(fixtures),native_calls_total=2*len(fixtures),differences=len(diffs),before_cycles=sum(x['cycles']for x in a['records']),after_cycles=sum(y['cycles']for y in b['records']),max_ratio=max(ratios),min_ratio=min(ratios)),indent=2))
