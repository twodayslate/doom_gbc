"""Observe real opaque-cell continuation, PCM interrupts and stack bounds during controls."""
import sys,re,json,hashlib,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests')]
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors,finish_pages
p=argparse.ArgumentParser();p.add_argument('--wad',type=Path,required=True);p.add_argument('--rom',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--ticks',type=int,default=360);a=p.parse_args();raw=a.rom.read_bytes();syms={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) 0x([0-9a-fA-F]+)$',Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)}
entry=syms['_refine_opaque_cell'];bank=entry>>16;code=raw[bank*16384:(bank+1)*16384];start=entry&65535
predicate=bytes.fromhex('e8c1f8367b2272f834792270');pos=code.find(predicate);assert pos>=0 and code.count(predicate)==1
locals_size=(-code[start-16384+1])&255;retpos=code.find(bytes((0xe8,locals_size,0xc9)),start-16384);assert retpos>=0
signature=bytes.fromhex('af e01a')+b''.join(bytes((0x2a,0xe0,r))for r in range(0x30,0x40))+bytes.fromhex('3e80 e01a 3e87 e01e e1 d1 c1 f1 d9');assert raw[:16384].count(signature)==1
zero_prefix=bytes.fromhex('e8f42150af2a4f46cb78')
cache_prefix=bytes.fromhex('e8e8fa a6c1 3d')
assert raw.count(zero_prefix)==raw.count(cache_prefix)==1, 'Plane local-allocation prologue changed; inspect source before relocating hooks'
zero_offset=raw.index(zero_prefix);cache_offset=raw.index(cache_prefix)
def native_address(offset):
 return offset//16384,offset%16384+(16384 if offset>=16384 else 0)
rows=[];w=Wad(a.wad)
for mode in (1,0,3):
 m=Mission(raw,w,6);cam=Camera(raw,m,6,sound=True);gb=cam.gb;state={'in':False,'in_prepare':False,'pending':None,'min_sp':65535,'pcm_min_sp':65535,'helper_min_sp':65535,'predicate_min_sp':65535,'math_min_sp':65535,'prepare_min_sp':65535,'zero_min_sp':65535,'cache_min_sp':65535,'pcm_uploads':0,'pcm_during_helper':0,'pcm_during_prepare':0,'zero_entries':0,'crashes':0,'entry_pcm_mapped':0};calls=[];active=[]
 cam.view(-1136-m.ox,m.oy+1520,128,mode,hidden=range(m.objects));clear_actors(gb);finish_pages(gb)
 def enter(_):
  sp=gb.register_file.SP;state['in']=True;state['pending']={'frame':gb.frame_count,'col':gb.memory[0xffa8],'bearing':gb.memory[0xffb5],'cell':gb.memory[sp+6]+256*gb.memory[sp+7],'prior':gb.memory[0xffef],'sp':sp,'pcm_mapped':gb.memory[0xcd0f]};state['entry_pcm_mapped']+=int(gb.memory[0xcd0f]!=0)
 def returned(_):
  info=state['pending'];info['result']=gb.register_file.A;info['raw']=gb.memory[info['cell']];calls.append(info);state['in']=False
 def locals_hook(kind):
  def at(_):
   sp=gb.register_file.SP;state[kind]=min(sp,state[kind]);state['min_sp']=min(state['min_sp'],sp)
  return at
 def math_hook(_):
  if state['in']:state['math_min_sp']=min(state['math_min_sp'],gb.register_file.SP);state['min_sp']=min(state['min_sp'],gb.register_file.SP)
  if state['in_prepare']:state['prepare_min_sp']=min(state['prepare_min_sp'],gb.register_file.SP);state['min_sp']=min(state['min_sp'],gb.register_file.SP)
 def begin_prepare(_):state['in_prepare']=True
 def finish_prepare(_):state['in_prepare']=False
 def zero_locals(_):
  state['zero_entries']+=1
  locals_hook('zero_min_sp')(None)
 def pcm(_):
  state['pcm_uploads']+=1
  if state['in']:state['pcm_during_helper']+=1;state['pcm_min_sp']=min(state['pcm_min_sp'],gb.register_file.SP);state['min_sp']=min(state['min_sp'],gb.register_file.SP)
  if state['in_prepare']:state['pcm_during_prepare']+=1;state['prepare_min_sp']=min(state['prepare_min_sp'],gb.register_file.SP);state['min_sp']=min(state['min_sp'],gb.register_file.SP)
 def crash(_):state['crashes']+=1
 gb.hook_register(bank,start,enter,None);gb.hook_register(bank,start+2,locals_hook('helper_min_sp'),None);gb.hook_register(bank,pos+16384+2,locals_hook('predicate_min_sp'),None);gb.hook_register(bank,retpos+16384+2,returned,None)
 for name,callback in (('_render_columns',begin_prepare),('_draw_native_columns',finish_prepare)):
  address=syms[name];gb.hook_register(address>>16,address&65535,callback,None)
 gb.hook_register(*native_address(zero_offset+2),zero_locals,None)
 gb.hook_register(*native_address(cache_offset+2),locals_hook('cache_min_sp'),None)
 for name in ('__mullong','__mulint','__divslong','__divulong'):
  if name in syms:gb.hook_register(syms[name]>>16,syms[name]&65535,math_hook,None)
 gb.hook_register(0,raw.index(signature),pcm,None);gb.hook_register(syms['___HandleCrash']>>16,syms['___HandleCrash']&65535,crash,None)
 gb.memory[0xc194:0xc196]=[0,0]
 gb.button('a',a.ticks)
 for tick in range(a.ticks):
  if tick%32==0:gb.button('right',4)
  if tick%32==16:gb.button('left',4)
  gb.memory[0xc19b]=100
  gb.tick(1,True)
  voices=[gb.memory[s+5]for s in(0xcd00,0xcd08,*range(0xce10,0xce40,8))if gb.memory[s]]
  if voices:active.append({'frame':gb.frame_count,'voices':voices})
  if state['crashes']:break
 unique=list({(c['col'],c['bearing'],c['cell'],c['result']):c for c in calls}.values());continued=[c for c in calls if c['result']<254];row={'mode':mode,'ticks':a.ticks,'position':position(gb),'yaw':gb.memory[0xc197],'game_state':gb.memory[0xc1a4],'state':state,'calls':len(calls),'continuations':len(continued),'unique':unique,'voice_frames':len(active),'voice_ids':sorted(set(v for s in active for v in s['voices']))};rows.append(row);print(json.dumps({k:v for k,v in row.items()if k!='unique'}),flush=True)
 assert row['game_state']==1 and not state['crashes'] and not state['entry_pcm_mapped'] and calls and continued,(mode,state)
 assert state['min_sp']>0xcecb,(mode,'renderer stack collision',state)
 assert state['pcm_uploads']>0 and active,(mode,'no actual sound')
 assert state['zero_entries']>0 and state['pcm_during_prepare']>0,(mode,'No real zero-portal or interrupted plane preparation observed',state)
 gb.stop(save=False)
report={'rom':str(a.rom.resolve()),'sha256':hashlib.sha256(raw).hexdigest(),'helper_entry':hex(entry),'predicate':hex((bank<<16)|pos+16384),'method':'Real held pistol fire and repeated left/right turns at independently legal M6 (-1136,-1520); read-only native entry/return, post-local-allocation, math and PCM hooks; no forced redraws. PCM-mapped critical marker must be zero at every banked helper entry.','records':rows};a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2));print('PASS',a.output)
