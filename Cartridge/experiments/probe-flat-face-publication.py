"""Observe partial-wall publication, exact outside pixels, and idle reuse.

The fixed Phobos Lab view previously lost a shallow floor rise. Geometry is
staged through the real game; hooks read actual compositor arguments and DMA
bytes, without forcing flags or replacing rendering code.
"""
import argparse
import sys,re,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
from test_surface_joins import CASES,visible_edges,FIXTURE,displayed_ink
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--rom',type=Path,required=True)
p.add_argument('--before-rom',type=Path)
p.add_argument('--wad',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--case',type=int,default=12,help='Independent join camera catalog index; default is the shallow Phobos Lab join.')
a=p.parse_args();rom=a.rom;before=a.before_rom;output=a.output;output.mkdir(parents=True,exist_ok=True)
raw=rom.read_bytes();symbols={k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$',Path(str(rom)+'.debug/symbols.noi').read_text(),re.M)}
wad=Wad(a.wad);number,x,y,yaw,*_=CASES[a.case];level=Mission(raw,wad,number)
fixture=np.load(FIXTURE);i=list(fixture['cases']).index(a.case);crests=fixture['crests'][i]
prefix='m5' if a.case==12 else f'case{a.case}'
results=[]
for mode in (1,3,0):
 camera=Camera(raw,level,number);g=camera.gb;state=dict(composing=False,background=None,resets=0,compositions=0,publications=0,mask_failures=[],pending_after=[],published={},epoch=0,published_epoch={},duplicate_publications=[],aggregate_publications=[],minimum_sp=65535)
 def note_sp(_=None):state['minimum_sp']=min(state['minimum_sp'],g.register_file.SP)
 def reset(_):state['resets']+=1;state['epoch']+=1
 def composing(_):state['composing']=True;state['compositions']+=1
 def background(_):note_sp()
 def background_ready(_):
  if state['composing']:state['background']=bytes(g.memory[3,0xbf80:0xbf90])
 def read_background(_):
  note_sp();state['background']=None
 def publish(_):
  note_sp()
  sp=g.register_file.SP;cell=g.memory[sp+6]+256*g.memory[sp+7];col=cell&31;row=cell>>5;shapes=[]
  key=(state['epoch'],cell)
  state['published_epoch'][key]=state['published_epoch'].get(key,0)+1
  if state['published_epoch'][key]>1:state['duplicate_publications'].append(dict(epoch=state['epoch'],cell=cell))
  for slot in (2*col,2*col+1):
   off=slot//10*32+slot%10
   record=g.memory[0xd036+off]
   if record!=255 and not record&32 and record&15==row:shapes.append(g.memory[0xd0b6+off])
  if not shapes:state['mask_failures'].append(dict(cell=cell,reason='no record'))
  else:
   mask=[False]*16
   for shape in shapes:
    lo=2*(shape&7);hi=2*(((shape>>3)&7)+1)
    mask[lo:hi]=[True]*(hi-lo)
   ink=bytes(g.memory[3,0xbf80:0xbf90]);bg=state['background']
   if bg is None or any(ink[j]!=bg[j] for j in range(16) if not mask[j]):state['mask_failures'].append(dict(cell=cell,shapes=shapes,reason='outside union changed'))
   if len(shapes)==2:
    intervals=[[shape&7,((shape>>3)&7)+1] for shape in shapes]
    disjoint=intervals[0][1]<=intervals[1][0] or intervals[1][1]<=intervals[0][0]
    state['aggregate_publications'].append(dict(epoch=state['epoch'],cell=cell,intervals=intervals,disjoint=disjoint,
      changed_bytes=[sum(ink[j]!=bg[j] for j in range(2*lo,2*hi)) if bg is not None else None for lo,hi in intervals]))
   state['published'][cell]=dict(ink=ink,palette=g.memory[sp+8])
  state['background']=None
  state['publications']+=1
 def completed(_):
  state['composing']=False;state['pending_after'].append(bool(g.memory[0xd136]&128))
 for name,callback in (('_reset_flat_faces',reset),('_paint_flat_faces',composing),('_write_dither_tile',background),('_publish_flat_face',publish),('_cache_plane_background',completed),('_read_flat_background',read_background),('_remap_flat_pixels',note_sp)):
  address=symbols[name];g.hook_register(address>>16,address&65535,callback,None)
 background_return=symbols['_remap_flat_pixels']-1
 assert background_return>>16==symbols['_read_flat_background']>>16
 offset=(background_return>>16)*0x4000+(background_return&65535)-0x4000
 assert raw[offset]==0xc9, 'Background bridge return ABI changed'
 g.hook_register(background_return>>16,background_return&65535,background_ready,None)
 camera.view(x-level.ox,level.oy-y,yaw,mode,hidden=range(level.objects));clear_actors(g);finish_pages(g)
 lcd_rgb=g.screen.ndarray[:112,:,:3].copy()
 actual,rgb=displayed_ink(g,True)
 Image.fromarray(rgb.astype(np.uint8)).save(output/f'{prefix}-mode{mode}.png')
 missing=[int(c) for c in np.flatnonzero(np.isfinite(crests)) if not visible_edges(rgb,int(c),int(crests[c]))]
 page=0x9c00 if g.memory[0xff40]&8 else 0x9800;publication_failures=[]
 for cell,expected in state['published'].items():
  row,col=divmod(cell,32);data=expected['ink']
  pixels=np.array([[((data[2*y]>>(7-x))&1)|(((data[2*y+1]>>(7-x))&1)<<1) for x in range(8)] for y in range(8)])
  if not np.array_equal(actual[8*row:8*row+8,8*col:8*col+8],pixels) or g.memory[1,page+cell]&7!=expected['palette']:
   publication_failures.append(cell)
 start={k:state[k] for k in ('resets','compositions','publications')};g.tick(300,True);idle={k:state[k]-v for k,v in start.items()}
 r=dict(mode=mode,expected_columns=int(np.isfinite(crests).sum()),missing_crest_columns=missing,published_tiles=state['publications'],outside_span_mask_failures=state['mask_failures'],pending_after_composition=state['pending_after'],idle_300_refreshes=idle)
 r['actual_published_tile_mismatches']=publication_failures
 r['aggregate_publications']=state['aggregate_publications']
 r['duplicate_cell_publications_in_epoch']=state['duplicate_publications']
 r['minimum_observed_compositor_sp']=state['minimum_sp']
 g.stop(save=False)
 unhooked=Camera(raw,level,number);native=unhooked.view(x-level.ox,level.oy-y,yaw,mode,hidden=range(level.objects));clear_actors(native);finish_pages(native)
 r['unhooked_rgb_identical']=bool(np.array_equal(native.screen.ndarray[:112,:,:3],lcd_rgb));unhooked.gb.stop(save=False)
 if mode==0 and before is not None:
  old=before.read_bytes();oldlevel=Mission(old,wad,number);cam=Camera(old,oldlevel,number);gb=cam.view(x-oldlevel.ox,oldlevel.oy-y,yaw,mode,hidden=range(oldlevel.objects));clear_actors(gb);finish_pages(gb)
  r['textured_before_after_rgb_identical']=bool(np.array_equal(gb.screen.ndarray[:112,:,:3],lcd_rgb));cam.gb.stop(save=False)
 results.append(r)
result=dict(rom=str(rom.resolve()),sha256=hashlib.sha256(raw).hexdigest(),script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),unchanged=rom.read_bytes()==raw,mission=number,case=a.case,camera=[x,y,yaw],records=results)
(output/f'{prefix}-publication.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
assert result['unchanged']
assert all(not r['missing_crest_columns'] and not r['outside_span_mask_failures'] and not r['actual_published_tile_mismatches'] and not any(r['pending_after_composition']) and not any(r['idle_300_refreshes'].values()) for r in results)
assert all(r['unhooked_rgb_identical'] for r in results)
if before is not None:assert results[-1]['textured_before_after_rgb_identical']
