"""Exact bounded-Q256 multiply native proof and per-kernel timing.

Both backends and their existing0/±1 first-operand dispatch run on native
SM83. Independent direct host multiplication defines every expected result.
"""
from pathlib import Path
import hashlib,itertools,json,random,re,statistics,struct,subprocess
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'build/optimization-lab/round3/edge-q256/proof';OUT.mkdir(parents=True,exist_ok=True)
original=(ROOT/'experiments/optimization-lab/round3/edge_q256_base.inc').read_text()
assert hashlib.sha256(original.encode()).hexdigest()=='49efa3c389a93bef5faf832156ed0c4075d4c02c99a4ccc5e25c3fc871523ec8'
trial=(ROOT/'experiments/optimization-lab/round3/edge_q256.inc').read_text()
def rename(s,prefix):
 for x,y in[('shore_multiply16',prefix+'_multiply'),('shore_scale',prefix+'_scale'),('source_multiply16',prefix+'_dispatch')]:s=s.replace(x,y)
 return s.replace('static int32_t','int32_t')
source='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define NAKED __naked
'''+rename(original,'baseline')+rename(trial,'trial')+'''
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 int16_t x=*(int16_t*)0xc120,y=*(int16_t*)0xc122;int32_t q;
 switch(*(uint8_t*)0xc127){
 case 0:q=baseline_multiply(x,y);break;
 case 1:q=trial_multiply(x,y);break;
 case 2:q=baseline_dispatch(x,y);break;
 default:q=trial_dispatch(x,y);break;}
 *(int32_t*)0xc128=q;*(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(source);rom=OUT/'probe.gbc'
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout+p.stderr
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
times={k:[]for k in range(4)};active={};ret=[];hooks=[]
def entered(mode):
 def f(_):
  if g.memory[0xc127]!=mode:return
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');assert not active
  active.update(mode=mode,start=g._cycles(),sp=sp)
  def done(_):
   assert active['mode']==mode and g.register_file.SP==active['sp']+2
   times[mode].append(g._cycles()-active['start']);active.clear()
  site=(0,pc);g.hook_register(*site,done,None);ret.append(site)
 return f
for mode,name in[(0,'baseline_multiply'),(1,'trial_multiply'),(2,'baseline_dispatch'),(3,'trial_dispatch')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,entered(mode),None);hooks.append(site)
rng=random.Random(0x256)
cases=list(itertools.product([-32768,-32767,-257,-256,-1,0,1,255,256,32766,32767],range(-256,257)))
cases.extend((rng.randrange(-32768,32768),rng.randrange(-256,257))for _ in range(5000))
cases.extend((x,y)for x in[-32768,-1,0,1,32767]for y in[-32768,-32767,-257,257,32766,32767])
cases.extend((rng.randrange(-32768,32768),rng.randrange(-32768,32768))for _ in range(5000))
records=[];digest=hashlib.sha256()
for x,y in cases:
 costs={};g.memory[0xc120:0xc124]=list(struct.pack('<hh',x,y))
 digest.update(struct.pack('<hh',x,y))
 for mode in range(4):
  g.memory[0xc127]=mode;g.memory[0xc110]=1
  scratch=bytes([0xa5]*32);g.memory[3,0xafe0:0xb000]=list(scratch)
  state=bytes(g.memory[3,0xa400:0xa600]);bank=bytes(g.memory[0x4000:0x4020]);n=len(times[mode])
  for _ in range(20):
   g.tick(1,False)
   if g.memory[0xc110]==165:break
  else:raise AssertionError(('timeout',mode,x,y))
  assert len(times[mode])==n+1 and not active
  out=int.from_bytes(g.memory[0xc128:0xc12c],'little',signed=True)
  assert out==x*y,('multiply',mode,x,y,out,x*y)
  after=bytes(g.memory[3,0xafe0:0xb000]);assert after[:15]==scratch[:15]and after[16:]==scratch[16:]
  assert bytes(g.memory[3,0xa400:0xa600])==state
  assert bytes(g.memory[0x4000:0x4020])==bank
  costs[mode]=times[mode][-1];g.hook_deregister(*ret.pop())
 records.append(dict(x=x,y=y,costs=costs))
for site in hooks:g.hook_deregister(*site)
g.stop(save=False)
def stats(v):return dict(calls=len(v),median=statistics.median(v),mean=statistics.mean(v),total=sum(v),min=min(v),max=max(v))
groups={
 'bounded_non_axis_value':lambda r:abs(r['y'])<=256 and r['x']not in[-1,0,1],
 'bounded_1_to_255':lambda r:1<=abs(r['y'])<=255 and r['x']not in[-1,0,1],
 'factor_zero':lambda r:r['y']==0 and r['x']not in[-1,0,1],
 'factor_abs256':lambda r:abs(r['y'])==256 and r['x']not in[-1,0,1],
 'full16_fallback':lambda r:abs(r['y'])>256 and r['x']not in[-1,0,1],
 'existing_first_axis_specialization':lambda r:r['x']in[-1,0,1]}
report=dict(status='PASS',method=__doc__,source_sha256=hashlib.sha256(source.encode()).hexdigest(),original_math_sha256=hashlib.sha256(original.encode()).hexdigest(),trial_math_sha256=hashlib.sha256(trial.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),cases=len(cases),native_returns=4*len(cases),case_digest=digest.hexdigest(),timing={str(k):stats(v)for k,v in times.items()},groups={name:{str(mode):stats([r['costs'][mode]for r in records if pred(r)])for mode in range(4)}for name,pred in groups.items()},SP_preserved=True,source_state_preserved=True,scratch_only_AFef_modified=True,ROM_window_preserved=True,limitations=['Native kernel timing excludes function callers, banking, draw setup, publication and gameplay.','LCD/timer/PCM sources are disabled in the standalone proof. Source-local full-renderer validation remains required.','Every factor−256..256 is covered at11 signed16 value boundaries, plus5000 bounded random and5030 wide/boundary cases. This is not exhaustive native coverage of all2^32 input pairs.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
