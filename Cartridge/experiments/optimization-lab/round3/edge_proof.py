"""Native exact physical-edge DDA proof, timings, stack and memory canaries."""
from pathlib import Path
import argparse,hashlib,itertools,json,random,re,statistics,struct,subprocess,sys
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(Path(__file__).parent))
from edge_math import initial,advance,direct
p=argparse.ArgumentParser();p.add_argument('--helper',type=Path,default=Path(__file__).with_name('edge_native.inc'));p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/round3/edge-proof');args=p.parse_args()
OUT=args.out;OUT.mkdir(parents=True,exist_ok=True)
frozen=(ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c').read_text()
prefix=frozen[frozen.index('#include "doom.h"'):frozen.index('/* SDCC\'s fixed-struct')]
helper=args.helper.read_text()
for name in['edge_basis','edge_prepare','edge_advance','edge_multiply']:
 helper=helper.replace('static void '+name,'void '+name)
source=prefix+helper+'''
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 switch(*(uint8_t*)0xc127){
 case 0:edge_basis();break;
 case 1:edge_prepare((SourceEdge*)*(uint16_t*)0xc12a,*(int16_t*)0xc120);break;
 case 2:edge_advance((SourceEdge*)*(uint16_t*)0xc12a);break;
 case 3:__asm
  ld hl,#0xc120
  ld a,(#0xc124)
  ld c,a
  ld a,(#0xc125)
  ld b,a
  call _edge_multiply
 __endasm;break;}
 *(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(source)
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');rom=OUT/'probe.gbc'
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c')],capture_output=True,text=True)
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
for mode,name in[(0,'edge_basis'),(1,'edge_prepare'),(2,'edge_advance'),(3,'edge_multiply')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,entered(mode),None);hooks.append(site)
def call(mode):
 g.memory[0xc127]=mode;g.memory[0xc110]=1
 g.memory[3,0xa6ff]=0xd3;g.memory[3,0xa7b0:0xa800]=[0x79]*80
 state=bytes(g.memory[3,0xa400:0xa600]);bank=bytes(g.memory[0x4000:0x4020])
 old=len(times[mode])
 for _ in range(40):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',mode))
 assert len(times[mode])==old+1 and not active
 assert bytes(g.memory[3,0xa400:0xa600])==state
 assert g.memory[3,0xa6ff]==0xd3 and bytes(g.memory[3,0xa7b0:0xa800])==bytes([0x79]*80)
 assert bytes(g.memory[0x4000:0x4020])==bank
 g.hook_deregister(*ret.pop())
def write32(at,v):g.memory[3,at:at+4]=list(struct.pack('<i',v))
def read48(at):return int.from_bytes(bytes(g.memory[3,at:at+6]),'little',signed=True)
rng=random.Random(0x3ed6e)
mul_cases=list(itertools.product([-2147483648,-2147483647,-65536,-1,0,1,65535,2147483647],[-32768,-1999,-95,-1,0,1,41,2081,32767]))
mul_cases.extend((rng.randrange(-2147483648,2147483648),rng.randrange(-32768,32768))for _ in range(2000))
for x,y in mul_cases:
 g.memory[0xc120:0xc126]=list(struct.pack('<ih',x,y));call(3)
 assert read48(0xa790)==x*y,('multiply',x,y,read48(0xa790))
cases=[]
for p,d,s,delta in itertools.product([1,255,65535,104857,2147483647],[-2147483648,-1,0,1,2147483647],[-65536,-1,0,1,65536],[-1999,-95,0,41,2081]):
 if -2147483648<=d+19*s<=2147483647:cases.append((p,d,s,delta))
for _ in range(2000):
 p=rng.randrange(1,2147483648);s=rng.randrange(-1000000,1000001)
 lo=max(-2147483648,-2147483648-19*s);hi=min(2147483647,2147483647-19*s)
 cases.append((p,rng.randrange(lo,hi+1),s,rng.randrange(-1999,2082)))
digest=hashlib.sha256();checks=0;constant_edges=0
for i,(p,d,s,delta)in enumerate(cases):
 write32(0xa4c4,p);write32(0xa4c8,s);write32(0xa4d4,d)
 call(0);k=768*p
 assert[read48(0xa700),read48(0xa706),read48(0xa70c)]==[k,10368*p,28*k],('basis',p)
 at=0xa740+14*(i%4)
 g.memory[3,0xa740:0xa778]=[0xa5]*56
 g.memory[0xc120:0xc122]=list(struct.pack('<h',delta));g.memory[0xc12a:0xc12c]=list(struct.pack('<H',at))
 call(1);expected=initial(p,d,s,delta)
 constant=bool(g.memory[3,at+13]&64)
 assert not constant or(delta*s==0 or(expected[2]==0 and delta*s<0)or(expected[2]==28 and delta*s>0))
 constant_edges+=constant
 for c in range(20):
  actual=[read48(at),read48(at+6),g.memory[3,at+12],bool(g.memory[3,at+13]&128)]
  if constant:assert actual[1]==0 and actual[2]==expected[2] and g.memory[3,at+13]==64
  else:assert actual==expected,('DDA',i,(p,d,s,delta),c,actual,expected)
  assert actual[2]==direct(p,d+c*s,delta)
  for j in range(4):
   if j!=i%4:assert bytes(g.memory[3,0xa740+14*j:0xa740+14*(j+1)])==bytes([0xa5]*14)
  digest.update(bytes([actual[2]]));checks+=1
  if c<19:call(2);advance(expected,k)
for site in hooks:g.hook_deregister(*site)
g.stop(save=False)
def stats(v):return dict(calls=len(v),median=statistics.median(v),mean=statistics.mean(v),min=min(v),max=max(v),total=sum(v))
report=dict(status='PASS',scope=__doc__,helper_sha256=hashlib.sha256(args.helper.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),multiply_cases=len(mul_cases),affine_spans=len(cases),constant_edges=constant_edges,column_checks=checks,native_returns=sum(map(len,times.values())),band_digest=digest.hexdigest(),timing={str(k):stats(v)for k,v in times.items()},SP_preserved=True,source_state_canaries_preserved=True,other_edge_canaries_preserved=True,scratch_boundaries_preserved=True,ROM_window_preserved=True,limitations=['Source Q256 camera denominator must remain signed32 throughout the20-column span.','Positive plane and live-height delta−1999..2081 define the renderer domain. Signed multiplication is separately checked across the full signed32×signed16 domain.','Standalone interrupts/LCD are disabled; this is native kernel timing rather than full gameplay FPS or PCM proof.'])
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
