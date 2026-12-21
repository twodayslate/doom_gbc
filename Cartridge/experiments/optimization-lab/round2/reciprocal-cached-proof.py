"""Independent native row-cache/guard proof and kernel timing.

Recompiles the literal cached diagnostic helpers and production copy_rom.
All source planes are positive, as guaranteed by project_segment. No
production edits; native kernel timing is not complete gameplay FPS.
"""
from pathlib import Path
import hashlib,itertools,json,random,re,statistics,struct,subprocess,sys
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/reciprocal-cached-compact/proof'
OUT.mkdir(parents=True,exist_ok=True)
candidate=ROOT/'build/optimization-lab/round2/reciprocal-cached-compact/source.c'
text=candidate.read_text()
prefix=text[text.index('#include "doom.h"'):text.index('/* SDCC\'s fixed-struct')]
helpers=text[text.index('static uint32_t source_reciprocal_multiply'):text.index('static uint8_t paint_segment')]
helpers=helpers.replace('static uint32_t source_reciprocal_multiply','uint32_t source_reciprocal_multiply').replace('static uint16_t source_axis_depth','uint16_t source_axis_depth').replace('static uint16_t source_axis_reciprocal','uint16_t source_axis_reciprocal').replace('static uint16_t source_ray_depth','uint16_t source_ray_depth').replace('static void source_stage_axis_rows','void source_stage_axis_rows')
probe=prefix+helpers+'''
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 switch(*(uint8_t*)0xc127){
 case 0:source_stage_axis_rows();break;
 case 1:*(uint16_t*)0xc128=source_axis_depth();break;
 case 2:*(uint16_t*)0xc128=source_ray_depth();break;}
 *(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(probe)
fixed=ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup/fixed.c'
table_path=ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup/axis-reciprocal.bin'
table=table_path.read_bytes()
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
rom=OUT/'probe.gbc'
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo512','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c'),str(fixed),str(table_path.with_name('axis_table.c'))],capture_output=True,text=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr)
assert p.returncode==0,p.stdout+p.stderr
assert rom.read_bytes()[497*16384:497*16384+len(table)]==table
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
timing={0:[],1:[],2:[]};pending={};ret_hooks=[];hooks=[];branch_counts={'reciprocal':0,'generic':0};active_branch=[]
def entered(mode):
 def f(_):
  if g.memory[0xc127]!=mode:return
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');assert not pending
  pending.update(mode=mode,sp=sp,start=g._cycles())
  def done(_):
   assert pending['mode']==mode and g.register_file.SP==pending['sp']+2
   timing[mode].append(g._cycles()-pending['start']);pending.clear()
  site=(0,pc);g.hook_register(*site,done,None);ret_hooks.append(site)
 return f
for mode,name in[(0,'source_stage_axis_rows'),(1,'source_axis_depth'),(2,'source_ray_depth')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,entered(mode),None);hooks.append(site)
def branch(name):
 def f(_):
  if g.memory[0xc127]==1:branch_counts[name]+=1;active_branch.append(name)
 return f
for name,symbol in[('reciprocal','source_axis_reciprocal'),('generic','source_ray_depth')]:
 z=sy['_'+symbol];site=(z>>16,z&65535)
 # source_ray_depth already owns a hook. Combine callbacks at that address.
 if site in hooks:
  g.hook_deregister(*site);g.hook_register(*site,lambda _,a=entered(2),b=branch(name):(a(None),b(None)),None)
 else:g.hook_register(*site,branch(name),None);hooks.append(site)
def call(mode):
 g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
 bank=bytes(g.memory[0x4000:0x4020]);g.memory[0xc127]=mode;g.memory[0xc110]=1
 before=len(timing[mode]);active_branch.clear()
 for _ in range(40):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',mode))
 assert len(timing[mode])==before+1 and not pending
 assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
 assert bytes(g.memory[0x4000:0x4020])==bank
 g.hook_deregister(*ret_hooks.pop())
 return int.from_bytes(g.memory[0xc128:0xc12a],'little')
offsets=[128,192,64,0]
state=bytes([0xa5]*768);cache_checks=0
for yaw in range(256):
 g.memory[3,0xa400:0xa700]=list(state)
 g.memory[3,0xa700:0xa800]=[0x6b]*256
 g.memory[0xc197]=yaw
 call(0)
 expected=b''.join(table[((yaw+v)&255)*60:((yaw+v)&255)*60+60]for v in offsets)
 assert bytes(g.memory[3,0xa700:0xa7f0])==expected,('cache',yaw)
 assert bytes(g.memory[3,0xa400:0xa700])==state
 assert bytes(g.memory[3,0xa7f0:0xa800])==bytes([0x6b]*16)
 cache_checks+=80
sin=list(map(int,re.findall(r'-?\d+',(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text().split('[]={')[1].split('}')[0])))
rng=random.Random(0xcac4e)
cases=[]
# Actual axis denominators and every orientation/column at64 yaw headings.
for yaw in range(0,256,4):
 for normal,col in itertools.product(range(4),range(20)):
  phase=(yaw+offsets[normal])&255
  d=sin[(phase+64)&255]*80-sin[phase]*(col*8-76)
  p=[1,64,512,4096,13107][(yaw//4+normal+col)%5]
  cases.append((normal,col,p,d,0,p*20480))
# Guard boundaries independent of the yaw table; eligible entries are staged
# with an independently recomputed coefficient for the supplied denominator.
for normal,p,d,side in itertools.product([0,1,2,3,4,255],[1,13107,13108,65535,65536,2147483647],[-2147483648,-1,0,1,65535,65536,2147483647],[0,1,20]):
 n=p*20480 if p<=13107 and side==0 else rng.randrange(2147483648)
 cases.append((normal,rng.randrange(20),p,d,side,n))
for _ in range(2000):
 normal=rng.randrange(8);p=rng.choice([rng.randrange(1,13108),rng.randrange(1,2147483648)])
 d=rng.choice([rng.randrange(1,65536),rng.randrange(-2147483648,2147483648)])
 side=rng.randrange(21);n=p*20480 if p<=13107 and side==0 else rng.randrange(2147483648)
 cases.append((normal,rng.randrange(20),p,d,side,n))
records=[]
def coefficient(d):
 s=16-d.bit_length();return ((1<<31)-1)//(d<<s),19-s
for i,(normal,col,p,d,side,n)in enumerate(cases):
 before=bytearray(state);before[0x28]=normal;before[0x74]=col;before[0x75]=side
 struct.pack_into('<i',before,0xc4,p);struct.pack_into('<ii',before,0xd0,n,d)
 eligible=normal<4 and p<=13107 and side==0 and 0<d<=65535
 if eligible:
  # Coefficients for this supplied D. Full native row/table staging was
  # independently checked for all256 yaws immediately above.
  r,s=coefficient(d);at=0xa700+normal*60+col*3
  g.memory[3,at:at+3]=list(struct.pack('<HB',r,s))
 if d<=0 or(d>>side)==0:expected=0
 else:
  expected=n//(d>>side)
  expected=0 if expected>32767 else max(1,expected)
 costs={}
 for mode in[1,2]:
  g.memory[3,0xa400:0xa700]=list(before)
  cache=bytes(g.memory[3,0xa700:0xa800])
  out=call(mode)
  assert bytes(g.memory[3,0xa400:0xa700])==before,('state',i,mode)
  assert bytes(g.memory[3,0xa700:0xa800])==cache,('cache modified',i,mode)
  if mode==1:
   assert active_branch==['reciprocal' if eligible else 'generic'],('guard',i,active_branch,eligible)
   raw=min(32768,max(1,p*20480//d))if eligible else expected
   assert out==raw,('raw',i,cases[i],out,raw)
  assert(0 if out>32767 else out)==expected,('quotient',i,mode,cases[i],out,expected)
  costs[mode]=timing[mode][-1]
 records.append(dict(eligible=eligible,costs=costs))
for site in hooks:g.hook_deregister(*site)
g.stop(save=False)
def stats(v):return dict(calls=len(v),median=statistics.median(v),mean=statistics.mean(v),total=sum(v),min=min(v),max=max(v))
report=dict(status='PASS',scope=__doc__,candidate_source_sha256=hashlib.sha256(candidate.read_bytes()).hexdigest(),probe_source_sha256=hashlib.sha256(probe.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),table_sha256=hashlib.sha256(table).hexdigest(),staged_yaws=256,staged_coefficients=cache_checks,depth_cases=len(cases),native_returns=sum(map(len,timing.values())),branches=branch_counts,stats={str(k):stats(v)for k,v in timing.items()},depth_groups={name:{str(mode):stats([r['costs'][mode]for r in records if r['eligible']==flag])for mode in[1,2]}for name,flag in[('eligible',True),('fallback',False)]},SP_preserved=True,source_state_and_cache_canaries_preserved=True,scratch_boundaries_preserved=True,ROM_window_restored=True,limitations=['Positive P is guaranteed by project_segment; nonpositive source planes are rejected before this helper and are outside its guard contract.','Eligible raw overflow sentinel32768 is canonicalized to renderer rejection0 for comparison with generic helper.','Kernel has no active timer/LCD/PCM source; final full-ROM sound/input stress remains separate.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
