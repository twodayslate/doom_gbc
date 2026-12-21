"""Whole-window native ladder attribution; real turns, LCD frames and IRQ work.

Hooks only observe CPU boundaries. No renderer, simulation, IRQ, or publication
work is skipped by hooks. Fixture/live-sector/audio setup happens before timing.
PCM-bypass ROMs skip only mixing, retaining timer input/35Hz command production.
"""
from pathlib import Path
import argparse,collections,hashlib,io,json,re,struct,sys
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors,finish_pages
from doom_sounds import encode
OUT=ROOT/'build/optimization-lab/round3/ladder'
OP3={1,8,17,33,49,194,195,196,202,204,205,210,212,218,220,234,250}
OP2={6,14,16,22,24,30,32,38,40,46,48,54,56,62,203,198,206,214,222,224,230,232,238,240,246,248,254}

class Attribution:
 def __init__(self,g,raw,symbols):
  self.g=g;self.raw=raw;self.sy=symbols;self.stack=[];self.pending=collections.defaultdict(list);self.sites=set();self.entries=collections.defaultdict(list);self.irq_exit={};self.exclusive=collections.Counter();self.calls=collections.Counter();self.completed=collections.Counter();self.inclusive=collections.defaultdict(list);self.source_returns=[];self.irq_samples=[];self.failures=[];self.start=self.last=g._cycles();self.enabled=True
  functions={'_draw_performance':'render','_render_source_bsp':'render.source','_geometry_source_pack':'presentation.pack','_game_tick':'simulation','_poll_controls_banked':'input.poll','_finish_frame':'presentation.poll'}
  for symbol,cat in functions.items():
   z=symbols[symbol];site=(z>>16,z&65535);self.entries[site].append((symbol,cat));self.ensure(site)
  self.entries[0,0x40].append(('irq.vblank','irq.vblank'));self.ensure((0,0x40))
  self.entries[0,0x50].append(('irq.timer','irq.timer'));self.ensure((0,0x50))
  self.irq_exit[0,0x9b]='irq.vblank';self.ensure((0,0x9b));assert raw[0x9b]==0xd9
  pc=symbols['.timer_ISR']&65535;end=symbols['_fill_win_rect']&65535
  while pc<end:
   op=raw[pc];width=3 if op in OP3 else 2 if op in OP2 else 1
   if op==0xd9:self.irq_exit[0,pc]='irq.timer';self.ensure((0,pc))
   pc+=width
  assert pc==end
 def cat(self):return self.stack[-1]['cat']if self.stack else'other.loop-queue-music-or-wait'
 def accrue(self):
  now=self.g._cycles();assert now>=self.last,(now,self.last);self.exclusive[self.cat()]+=now-self.last;self.last=now;return now
 def ensure(self,site):
  if site not in self.sites:self.g.hook_register(*site,self.event,site);self.sites.add(site)
 def event(self,site):
  if not self.enabled:return
  g=self.g;now=self.accrue();sp=g.register_file.SP
  for item in self.pending.pop((*site,sp),[]):
   self.inclusive[item['name']].append(now-item['start']);self.completed[item['name']]+=1
   if item in self.stack:self.stack.remove(item)
   else:self.failures.append(['missing-function-frame',item['name']])
   if item['name']=='_render_source_bsp':self.source_returns.append(g.register_file.A)
  if site in self.irq_exit:
   name=self.irq_exit[site]
   if self.stack and self.stack[-1]['name']==name:
    q=self.stack.pop();self.exclusive[name]+=16;self.last=now+16;self.inclusive[name].append(now+16-q['start']);self.completed[name]+=1
   elif any(q['name']==name for q in self.stack):self.failures.append(['unbalanced-irq',name,[q['name']for q in self.stack]])
  for name,cat in self.entries[site]:
   irq=name.startswith('irq.')
   if irq:
    # CPU interrupt entry pushes PC and takes20 clocks before vector fetch.
    self.exclusive[self.cat()]-=20;self.exclusive[cat]+=20
    self.stack.append(dict(name=name,cat=cat,start=now-20));self.calls[name]+=1
    if name=='irq.timer'and len(self.irq_samples)<12:self.irq_samples.append(dict(IE=g.memory[0xffff],TAC=g.memory[0xff07],TMA=g.memory[0xff06],voices=[g.memory[a]for a in [0xcd00,0xcd08,0xce10]],extended=g.memory[0xce58]))
   else:
    pc=int.from_bytes(g.memory[sp:sp+2],'little');bank=0 if pc<0x4000 or pc>=0x8000 else g.memory[self.sy['__current_bank']&65535];ret=(bank,pc);self.ensure(ret)
    q=dict(name=name,cat=cat,start=now);self.stack.append(q);self.pending[(*ret,sp+2)].append(q);self.calls[name]+=1
 def finish(self):
  stop=self.accrue();self.enabled=False
  cleanup=[]
  for site in self.sites:
   try:self.g.hook_deregister(*site)
   except ValueError as e:cleanup.append(dict(site=list(site),error=str(e),byte=self.g.memory[site[0],site[1]]))
  elapsed=stop-self.start;assert sum(self.exclusive.values())==elapsed
  return dict(elapsed_cycles=elapsed,seconds=elapsed/8388608,exclusive_cycles=dict(self.exclusive),exclusive_percent={k:100*v/elapsed for k,v in self.exclusive.items()},calls=dict(self.calls),completed=dict(self.completed),inclusive_cycles={k:v for k,v in self.inclusive.items()},source_returns=self.source_returns,irq_samples=self.irq_samples,open_at_stop=[q['name']for q in self.stack],failures=self.failures,cleanup_failures=cleanup,interrupt_entry_cycles_charged=20,RETI_cycles_charged=16,clock_hz=8388608)

def voice_setup(g,raw,mode):
 for addr in [0xcd00,0xcd08,0xce10,0xce18,0xce20,0xce28,0xce30,0xce38]:g.memory[addr]=0
 g.memory[0xce58]=0
 if mode not in ['three-voices','pcm-bypass']:return dict(kind='quiet;all8voicebankszero')
 wad=Wad('/tmp/doom-sprite-splicing/doom1.wad');clip=encode(wad.data['DSBAREXP']);at=raw.find(clip,0x400000);assert at>=0;physical=at//16384;pointer=0x4000+at%16384;blocks=len(clip)//16;assert blocks>=550 and pointer+len(clip)<=0x8000
 for i,addr in enumerate([0xcd00,0xcd08,0xce10]):
  g.memory[addr:addr+8]=struct.pack('<BHHBBB',physical&255,pointer,blocks,i+1,64,0);g.memory[0xce50+i]=8
 g.memory[0xce58]=1
 return dict(kind='Three simultaneous native DSBAREXP clips;installedoncebeforetiming',physical_bank=physical,pointer=pointer,blocks=blocks,duration_seconds=blocks/(1024/3),clip_sha256=hashlib.sha256(clip).hexdigest())

def setup(name,mode,host_sound=True):
 label=name+('-pcm-bypass'if mode=='pcm-bypass'else'');rom=OUT/(label+'.gbc');raw=rom.read_bytes();meta=json.loads((OUT/(label+'.json')).read_text());sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(rom)+'.debug/symbols.noi').read_text(),re.M)}
 m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=host_sound,readiness_refreshes=900);g=cam.view(1856,1616,0,1,geometry=True,hidden=range(m.objects));clear_actors(g)
 for key,values in meta['sectors'].items():g.memory[0xc500+8*int(key):0xc508+8*int(key)]=values
 g.memory[0xc2d9]=0;g.memory[0xc1a6]=1;finish_pages(g)
 return cam,g,raw,sy,meta

def measure(name,mode,refreshes=90,repetition=0,host_sound=True,observe=True):
 cam,g,raw,sy,meta=setup(name,mode,host_sound);voice=voice_setup(g,raw,mode);before=dict(PC=g.register_file.PC,SP=g.register_file.SP,current_bank=g.memory[0xff90],command_write=int.from_bytes(g.memory[0xcd10:0xcd12],'little'),command_read=int.from_bytes(g.memory[0xcd12:0xcd14],'little'),sim_tic=g.memory[0xcd14],wall_tic=g.memory[0xcd6d],yaw=g.memory[0xc197],position=list(position(g)),IE=g.memory[0xffff],TAC=g.memory[0xff07]);previous=g.screen.ndarray[:112].tobytes();page=g.memory[0xff40]&8;changes=pages=last=hold=0;frames=[];snapshots=[];probe=Attribution(g,raw,sy) if observe else None;start=g._cycles();g.button_press('right')
 for frame in range(1,refreshes+1):
  g.tick(1,True);pixels=g.screen.ndarray[:112].tobytes();changed=pixels!=previous
  if changed:changes+=1;hold=max(hold,frame-last);last=frame;previous=pixels
  p=g.memory[0xff40]&8
  if p!=page:pages+=1;page=p
  frames.append(dict(refresh=frame,cycles=g._cycles()-start,lcd_sha256=hashlib.sha256(pixels).hexdigest(),yaw=g.memory[0xc197],changed=changed,page=p,command_write=int.from_bytes(g.memory[0xcd10:0xcd12],'little'),command_read=int.from_bytes(g.memory[0xcd12:0xcd14],'little')))
  if frame in [1,30,60,90]:snapshots.append((frame,g.screen.ndarray[:,:,:3].copy()))
 g.button_release('right');result=probe.finish() if probe else dict(elapsed_cycles=g._cycles()-start,seconds=(g._cycles()-start)/8388608,failures=[],source_returns=[]);hold=max(hold,refreshes-last)
 after=dict(PC=g.register_file.PC,SP=g.register_file.SP,current_bank=g.memory[0xff90],command_write=int.from_bytes(g.memory[0xcd10:0xcd12],'little'),command_read=int.from_bytes(g.memory[0xcd12:0xcd14],'little'),sim_tic=g.memory[0xcd14],wall_tic=g.memory[0xcd6d],yaw=g.memory[0xc197],position=list(position(g)),IE=g.memory[0xffff],TAC=g.memory[0xff07],command_overflow=g.memory[0xcd18],voice_blocks=[int.from_bytes(g.memory[a+3:a+5],'little')for a in [0xcd00,0xcd08,0xce10]],voice_banks=[g.memory[a]for a in [0xcd00,0xcd08,0xce10]])
 assert before['position']==after['position']==[1856,1616]and before['yaw']!=after['yaw']and not after['command_overflow'];assert not result['failures'];assert all(v==1 for v in result['source_returns']);assert not observe or result['calls']['irq.timer']>400
 if mode=='pcm-bypass':assert after['voice_blocks']==[voice['blocks']]*3
 if mode=='three-voices':assert all(0<v<voice['blocks']for v in after['voice_blocks'])
 label=f'{name}-{mode}'+('-host-sound-off'if not host_sound else'')+('-unprofiled'if not observe else'')+f'-r{repetition}'
 for f,rgb in snapshots:Image.fromarray(rgb).save(OUT/(label+f'-frame{f}.png'))
 record=dict(fixture=name,mode=mode,repetition=repetition,observational_hooks=observe,host_sound_emulated=host_sound,rom_sha256=hashlib.sha256(raw).hexdigest(),refreshes=refreshes,changed_frames=changes,publications=pages,visible_fps=changes/result['seconds'],publication_fps=pages/result['seconds'],longest_hold_refreshes=hold,before=before,after=after,audio_setup=voice,frames=frames,**result)
 (OUT/(label+'.json')).write_text(json.dumps(record,indent=2)+'\n');cam.gb.stop(save=False);return record

def main():
 p=argparse.ArgumentParser();p.add_argument('--fixture',choices=['empty','doorway','stairs']);p.add_argument('--mode',choices=['quiet','three-voices','pcm-bypass']);p.add_argument('--repeats',type=int,default=3);p.add_argument('--refreshes',type=int,default=90);p.add_argument('--host-sound-off-control',action='store_true');p.add_argument('--unprofiled',action='store_true');a=p.parse_args();records=[]
 for name in [a.fixture]if a.fixture else['empty','doorway','stairs']:
  for mode in [a.mode]if a.mode else['quiet','three-voices','pcm-bypass']:
   for rep in range(a.repeats):
    r=measure(name,mode,a.refreshes,rep,not a.host_sound_off_control,not a.unprofiled);records.append(r);print(json.dumps({k:r[k]for k in ['fixture','mode','repetition','host_sound_emulated','elapsed_cycles','visible_fps','changed_frames','publications','exclusive_percent','calls','before','after']if k in r}),flush=True)
 out=OUT/('measurement'+('-'+a.fixture if a.fixture else'')+('-'+a.mode if a.mode else'')+('-host-sound-off'if a.host_sound_off_control else'')+('-unprofiled'if a.unprofiled else'')+'.json');out.write_text(json.dumps(dict(method=__doc__,cpu_hz=8388608,target30_budget_cycles=8388608/30,records=records),indent=2)+'\n')
if __name__=='__main__':main()
