"""Exercise cache ownership loss through real movement and automap controls.

Caller invalidations remain authenticated emulator hooks, not ROM instructions.
This checks the explicit feasibility contract and rejects stale program bytes.
"""
from pathlib import Path
import hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(Path(__file__).parent)]
from regions_cache_test import attach,cleanup,OUT,ROM
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import finish_pages

def main():
 raw=ROM.read_bytes();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(ROM)+'.debug/symbols.noi').read_text(),re.M)};m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);g=cam.gb;c,h,p=attach(g,raw,sy)
 g=cam.view(4032,1856,129,1,geometry=True);finish_pages(g);programs=[bytes.fromhex(s)for s in json.loads((OUT.parent/'regions-program/programs.json').read_text())];records=[];checked=0
 def check():
  nonlocal checked
  if g.memory[0xc2fb]:
   rid=int(g.memory[3,0xa5ec]);length=int.from_bytes(g.memory[3,0xa5e8:0xa5ea],'little');assert rid<len(programs)and length==len(programs[rid]),(rid,length)
   assert bytes(g.memory[3,0xaa30:0xaa30+length])==programs[rid],rid
   checked+=1
 for buttons,frames in [(['up'],180),([],90),(['down'],180),([],120),(['start'],6),([],180),(['start'],6),([],180)]:
  before=dict(c)
  for key in ['up','down','start']:
   if key in buttons:g.button_press(key)
   else:g.button_release(key)
  for f in range(frames):g.tick(1,False);check()
  r=dict(buttons=buttons,refreshes=frames,position=position(g),mode=int(g.memory[0xc1a4]),valid=int(g.memory[0xc2fb]),events={k:v-before.get(k,0)for k,v in c.items()});records.append(r);print(json.dumps(r),flush=True)
 assert c['_player_sector']>0 and c['program_stages']>1 and c['_game_panel']>0
 assert any(r['mode']==2 and r['valid']==0 for r in records),records
 assert records[-1]['mode']==1 and records[-1]['valid']==1
 cleanup(g,h);g.stop(save=False)
 (OUT/'cache-transitions.json').write_text(json.dumps(dict(method=__doc__,rom_sha256=hashlib.sha256(raw).hexdigest(),valid_refreshes_with_exact_cache=checked,records=records,owner_counts=dict(c)),indent=2)+'\n')
if __name__=='__main__':main()
