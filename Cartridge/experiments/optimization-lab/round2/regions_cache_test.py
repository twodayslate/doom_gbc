"""Safe ownership-hook diagnostic for native persistent ordering-program cache.

Renderer cache code is actual target assembly/C. Explicit caller invalidations
are authenticated PyBoy entry hooks for this isolated experiment, not yet ROM
instructions. Hooks do not advance emulated cycles. Therefore these results
are feasibility measurements, not a shippable cartridge or final FPS claim.
"""
from pathlib import Path
import argparse,collections,hashlib,json,re,statistics,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'experiments/optimization-lab')]
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors,finish_pages
from measure_variant import CASES
from benchmark_engine import measure
OUT=ROOT/'build/optimization-lab/round2/regions-cached'
ROM=OUT/'diagnostic.gbc'
# These exported entries either reset ownership, may use shared SRAM3, or
# dispatch a legacy renderer. The geometry-only game omits AI/weapons, but
# listing their scratch-owner boundaries makes the experiment contract explicit.
OWNERS=['_load_assets','_load_level_data','_prepare_performance','_geometry_tiles','_game_panel','_render_columns','_player_sector','_use','_collect_blockers','_advance_monsters','_alert_monsters','_player_hitscan','_sample_aim','_fill_cache']

def attach(g,raw,sym):
 counters=collections.Counter();hooks=[];proof={};baseline=(ROOT/'build/doom-source-bsp-v49.gbc').read_bytes()
 def owner(name):
  def callback(_):g.memory[0xc2fb]=0;counters[name]+=1
  return callback
 for name in OWNERS:
  if name not in sym:continue
  addr=sym[name];bank=addr>>16;pc=addr&65535;off=bank*16384+pc-0x4000 if bank else pc
  assert raw[off:off+8]==baseline[off:off+8],name
  proof[name]=dict(bank=bank,pc=pc,prefix=raw[off:off+8].hex())
  g.hook_register(bank,pc,owner(name),None);hooks.append((bank,pc))
 def dispatch(_):
  counters['draw_entry']+=1
  if not g.memory[0xc2fe] or g.memory[0xc196]:g.memory[0xc2fb]=0;counters['non_source_dispatch']+=1
 z=sym['_draw_performance'];g.hook_register(z>>16,z&65535,dispatch,None);hooks.append((z>>16,z&65535))
 def copy(_):
  sp=g.register_file.SP;dst=int.from_bytes(g.memory[sp+2:sp+4],'little')
  if dst==0xaa30:counters['program_stages']+=1
 z=sym['_copy_rom'];g.hook_register(z>>16,z&65535,copy,None);hooks.append((z>>16,z&65535))
 g.memory[0xc2fb]=0
 return counters,hooks,proof

def cleanup(g,hooks):
 for bank,pc in hooks:g.hook_deregister(bank,pc)

def run():
 raw=ROM.read_bytes();sha=hashlib.sha256(raw).hexdigest();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(ROM)+'.debug/symbols.noi').read_text(),re.M)}
 w=Wad('/tmp/doom-sprite-splicing/doom1.wad');m=Mission(raw,w,1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);g=cam.gb;counts,hooks,owner_proof=attach(g,raw,sy);records=[];failures=[]
 for name,x,y,yaw,opened in CASES:
  g=cam.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g);finish_pages(g);costs=[];state={'start':None};before=dict(counts)
  def start(_):state['start']=g._cycles()
  def finish(_):
   if state['start']is not None:costs.append(g._cycles()-state['start']);state['start']=None
  for n,f in [('_draw_performance',start),('_finish_frame',finish)]:
   z=sy[n]
   # dispatch hook already occupies draw entry: temporarily replace it while
   # source-only fixed views run, leaving all actual owner invalidators active.
   if n=='_draw_performance':g.hook_deregister(z>>16,z&65535)
   g.hook_register(z>>16,z&65535,f,None)
  for refresh in range(3000):
   g.memory[0xc1a6]=1;g.tick(1,False)
   if len(costs)>=5:break
  assert len(costs)==5,name
  for n in ['_draw_performance','_finish_frame']:
   z=sy[n];g.hook_deregister(z>>16,z&65535)
  # Restore conditional owner dispatch through an identical implementation.
  def dispatch(_):
   counts['draw_entry']+=1
   if not g.memory[0xc2fe]or g.memory[0xc196]:g.memory[0xc2fb]=0;counts['non_source_dispatch']+=1
  z=sy['_draw_performance'];g.hook_register(z>>16,z&65535,dispatch,None)
  finish_pages(g);expected=np.load(ROOT/'build/optimization-lab/baseline'/(name+'.npz'));actual=dict(pixels=np.asarray(g.screen.ndarray).copy(),canvas=np.array(g.memory[3,0xa800:0xaa30],dtype=np.uint8),depth=np.array(g.memory[0xc1b8:0xc208],dtype=np.uint8));diff={k:int(np.count_nonzero(expected[k]!=v))for k,v in actual.items()}
  assert not any(diff.values()),(name,diff)
  row=dict(name=name,median_cycles=statistics.median(costs),costs=costs,program_stages_during_five_draws=counts['program_stages']-before.get('program_stages',0),valid=int(g.memory[0xc2fb]),differences=diff)
  assert row['valid']==1 and row['program_stages_during_five_draws']==0,row
  records.append(row);print(json.dumps(row),flush=True)
 cleanup(g,hooks);g.stop(save=False)
 report=dict(method=__doc__,rom=str(ROM),rom_sha256=sha,owners=owner_proof,records=records)
 (OUT/'cache-measure.json').write_text(json.dumps(report,indent=2)+'\n')
 # Actual turns use complete controller inputs with all owner hooks active.
 turns=[]
 for scene,x,y,yaw in [('basic-hangar-69',3232,-3856,129),('basic-hangar-0',1596,-2533,61),('computer',2131,-2518,220)]:
  for route in ['right','left']:
   cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);g=cam.gb;c,h,pr=attach(g,raw,sy)
   g=cam.view(x-m.ox,m.oy-y,yaw,1,geometry=True);finish_pages(g);before=dict(c);r=measure(g,route,900,True);r.update(scene=scene,route=route,owner_counts={k:v-before.get(k,0)for k,v in c.items()},cache_valid=int(g.memory[0xc2fb]));turns.append(r);cleanup(g,h);g.stop(save=False);print(json.dumps({k:r[k]for k in ['scene','route','changed_lcd_fps','world_fps','owner_counts']}),flush=True)
 (OUT/'cache-actual-fps.json').write_text(json.dumps(dict(method=__doc__,rom_sha256=sha,records=turns),indent=2)+'\n')
if __name__=='__main__':run()
