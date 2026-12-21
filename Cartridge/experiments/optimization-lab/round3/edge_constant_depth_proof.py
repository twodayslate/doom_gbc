"""Independent exact per-wall zero-step depth reuse proof/native timing."""
from pathlib import Path
import hashlib,json,random,re,statistics,struct,subprocess,sys
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'build/optimization-lab/round3/edge-constant-depth/proof';OUT.mkdir(parents=True,exist_ok=True)
s=(ROOT/'build/optimization-lab/round3/edge-constant-depth/source.c').read_text()
prefix=s[s.index('#include "doom.h"'):s.index('static int32_t divide')]
ray=s[s.index('/* Generic source ray arithmetic.'):s.index('/* Paint an opaque source column')]
ray=ray.replace('static uint16_t source_segment_depth','uint16_t source_segment_depth').replace('static uint16_t source_ray_depth','uint16_t source_ray_depth')
source=prefix+ray+'''
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 uint16_t q;
 if(*(uint8_t*)0xc127)q=source_segment_depth();else q=source_ray_depth();
 S->depth=q;*(uint16_t*)0xc128=q;*(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(source);rom=OUT/'probe.gbc'
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout+p.stderr
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
timing={0:[],1:[]};pending={};ret=[];hooks=[];divisions={0:0,1:0};active_mode=0
def entered(mode):
 def f(_):
  if g.memory[0xc127]!=mode:return
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');assert not pending
  pending.update(mode=mode,start=g._cycles(),sp=sp)
  def done(_):
   assert pending['mode']==mode and g.register_file.SP==pending['sp']+2
   timing[mode].append(g._cycles()-pending['start']);pending.clear()
  site=(0,pc);g.hook_register(*site,done,None);ret.append(site)
 return f
def generic(_):
 divisions[g.memory[0xc127]]+=1
 entered(0)(None)
for mode,name in[(0,'source_ray_depth'),(1,'source_segment_depth')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,generic if mode==0 else entered(mode),None);hooks.append(site)
def call(mode):
 g.memory[0xc127]=mode;g.memory[0xc110]=1;before=len(timing[mode])
 g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
 bank=bytes(g.memory[0x4000:0x4020])
 for _ in range(30):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',mode))
 assert len(timing[mode])==before+1 and not pending
 assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
 assert bytes(g.memory[0x4000:0x4020])==bank
 g.hook_deregister(*ret.pop())
 return int.from_bytes(g.memory[0xc128:0xc12a],'little')
rng=random.Random(0xc0d0);cases=[]
for n in[0,1,32767,32768,65535,655360,2147483647]:
 for d in[-2147483648,-1,0,1,65535,65536,2147483647]:
  for side in[0,1,20,31]:cases.append((n,d,side,0))
for _ in range(1500):
 n=rng.randrange(2147483648);d=rng.randrange(1,2147483648);side=rng.randrange(21)
 step=0 if rng.randrange(2)else rng.randrange(-65535,65536)
 if -2147483648<=d+19*step<=2147483647:cases.append((n,d,side,step))
case_stats=[];columns=0
for n,d,side,step in cases:
 costs={0:[],1:[]};before_div=dict(divisions)
 for mode in[0,1]:
  state=bytearray([0xa5]*512);state[0x75]=side;struct.pack_into('<h',state,0xb6,int(step==0));struct.pack_into('<i',state,0xd0,n)
  g.memory[3,0xa400:0xa600]=list(state)
  for col in range(20):
   den=d+col*step;struct.pack_into('<i',state,0xd4,den);g.memory[3,0xa4d4:0xa4d8]=list(struct.pack('<i',den))
   if den<=0 or(den>>side)==0:q=0
   else:q=n//(den>>side);q=0 if q>32767 else max(1,q)
   out=call(mode);assert out==q,('quotient',mode,(n,d,side,step),col,out,q)
   struct.pack_into('<H',state,0xc2,q)
   if mode==1 and step==0:state[0xb6]=3
   assert bytes(g.memory[3,0xa400:0xa600])==state,('state',mode,(n,d,side,step),col)
   costs[mode].append(timing[mode][-1]);columns+=1
   if not q:break # actual renderer aborts immediately on rejection
 assert len(costs[0])==len(costs[1])
 expected_calls=len(costs[0])
 assert divisions[0]-before_div[0]==expected_calls
 assert divisions[1]-before_div[1]==(1 if step==0 else expected_calls)
 case_stats.append(dict(constant=step==0,columns=expected_calls,costs={str(k):sum(v)for k,v in costs.items()}))
for site in hooks:g.hook_deregister(*site)
g.stop(save=False)
def stats(v):return dict(calls=len(v),median=statistics.median(v),mean=statistics.mean(v),total=sum(v),min=min(v),max=max(v))
report=dict(status='PASS',method=__doc__,candidate_source_sha256=hashlib.sha256(s.encode()).hexdigest(),probe_source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),segments=len(cases),native_calls=columns,generic_helper_calls=divisions,timing={str(k):stats(v)for k,v in timing.items()},groups={name:{str(mode):dict(segments=sum(r['constant']==flag for r in case_stats),total_cycles=sum(r['costs'][str(mode)]for r in case_stats if r['constant']==flag),columns=sum(r['columns']for r in case_stats if r['constant']==flag))for mode in[0,1]}for name,flag in[('constant',True),('varying',False)]},SP_preserved=True,source_state_changes_only_depth_and_cache_flag=True,scratch_boundaries_preserved=True,ROM_window_preserved=True,limitations=['First eligible depth is always computed by the unchanged generic helper. Exact zero segment increment alone permits subsequent reuse.','The caller stores each returned depth immediately, and cache flags reset once per segment. Rejected q0 aborts the frame as in production.','Native kernel uses disabled LCD/timer sources; full-ROM PCM/input tests remain separate.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
