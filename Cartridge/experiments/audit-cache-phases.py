"""Verify native ray-cache invalidation for all exact camera integer phases."""
import sys,re,json,hashlib,argparse,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests')]
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
p=argparse.ArgumentParser();p.add_argument('--wad',type=Path,required=True);p.add_argument('--rom',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();r=a.rom.read_bytes();s={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) 0x([0-9a-fA-F]+)$',Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)};w=Wad(a.wad);m=Mission(r,w,6);c=Camera(r,m,6);g=c.view(-1136-m.ox,m.oy+1520,128,1,hidden=range(m.objects));clear_actors(g);finish_pages(g);base=(1184,3936);records=[];pending=[None]
def key(bank):return list(struct.unpack('<HH',bytes(g.memory[bank,0xd550:0xd554])))
def enter(_):
 bank=g.memory[0xc289];pending[0]={'position':list(struct.unpack('<HH',bytes(g.memory[0xc182:0xc186]))),'old_key':key(bank),'old_buffer':bank,'redraw':g.memory[0xc1a6]}
def leave(_):
 o=pending[0];bank=g.memory[0xc289];o.update(new_key=key(bank),new_buffer=bank,enabled=g.memory[bank,0xd554]);records.append(o)
entry=s['_begin_ray_frame'];ret=(s['_draw_performance']&65535)-1;assert r[(entry>>16)*16384+ret-16384]==0xc9;g.hook_register(entry>>16,entry&65535,enter,None);g.hook_register(entry>>16,ret,leave,None)
for phase in range(16):
 xy=(base[0]+(phase&3),base[1]+(phase>>2));g.memory[0xc182:0xc186]=struct.pack('<HH',*xy);g.memory[0xc1a6]=0
 g.button('right',2)
 for tick in range(240):g.memory[0xc19b]=100;g.tick(1,False)
assert records
for o in records:
 assert o['new_key']==o['position'],o
 expected=not o['redraw']and o['position']==o['old_key'];assert o['enabled']==expected,o
phases={(o['position'][0]&3,o['position'][1]&3)for o in records};changed=[o for o in records if o['position']!=o['old_key']];cached=[o for o in records if o['enabled']]
report={'rom':str(a.rom.resolve()),'sha256':hashlib.sha256(r).hexdigest(),'native_frames':len(records),'covered_exact_integer_phases':sorted(phases),'moved_origin_invalidations':len(changed),'stationary_reuses':len(cached),'records':records};a.output.write_text(json.dumps(report,indent=2));print({k:v for k,v in report.items()if k!='records'});assert len(phases)==16 and len(changed)>=15 and cached;g.stop(save=False)
