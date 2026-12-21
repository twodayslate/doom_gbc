"""Literal upper-bank reciprocal lookup plus exact native adapter.

Uses production copy_rom and actual MBC5 bank497. Axis orientations fold
into relative yaw, giving256*20*3=15360B, all coefficients generated. No
production edits. This is a native kernel/index/lookup cost, not full FPS.
"""
from pathlib import Path
import hashlib,json,re,statistics,struct,subprocess,sys
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup';OUT.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(Path(__file__).parent))
from depth_reciprocal import coefficient,expected
sin=list(map(int,re.findall(r'-?\d+',(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text().split('[]={')[1].split('}')[0])))
data=bytearray();denoms=[]
for yaw in range(256):
 for col in range(20):
  d=sin[(yaw+64)&255]*80-sin[yaw]*(col*8-76);denoms.append(d)
  r,s=coefficient(d)if d>0 else(0,0)
  data+=struct.pack('<HB',r,s)
assert len(data)==15360
(OUT/'axis-reciprocal.bin').write_bytes(data)
(OUT/'axis_table.c').write_text('#pragma bank 497\nconst unsigned char source_axis_reciprocals[]={'+','.join(map(str,data))+'};\n')
# Literal production fixed copy, with unchanged upper-bank interrupt/return
# restoration. Only retain the first function; no unrelated renderer code.
fixed=(ROOT/'plugins/phobos/engine/src/states/fixed.c').read_text();fixed=fixed[:fixed.index('/* Each projected switch')]
(OUT/'fixed.c').write_text(fixed)
probe=(ROOT/'build/optimization-lab/round2/depth-reciprocal/probe.c').read_text();probe=probe[:probe.index('void main(void){')]
probe='#include "doom.h"\n'+probe
probe+='''
static const Rom reciprocals={241u,(const uint8_t *)0xc000u};
uint16_t reciprocal_lookup(void){
 uint16_t index=(uint16_t)*(uint8_t*)0xc12cu*20u+*(uint8_t*)0xc12du;
 copy_rom(&reciprocals,index*3u,(void*)0xc124u,3u);
 return reciprocal_asm();
}
void main(void){__asm di
 ld sp,#0xcff0
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 if(*(uint8_t*)0xc127==3) *(uint16_t*)0xc128=reciprocal_lookup();
 else if(*(uint8_t*)0xc127==2) *(uint16_t*)0xc128=reciprocal_asm();
 else *(uint16_t*)0xc128=baseline();
 *(volatile uint8_t*)0xc110=165;}}
'''
(OUT/'probe.c').write_text(probe)
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');rom=OUT/'probe.gbc'
p=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo512','-Wm-ya4','-Wm-yC','-o',str(rom),str(OUT/'probe.c'),str(OUT/'fixed.c'),str(OUT/'axis_table.c')],text=True,capture_output=True)
(OUT/'compile.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout+p.stderr
raw=rom.read_bytes();assert raw[497*16384:497*16384+len(data)]==data
sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
timing={0:[],2:[],3:[]};hooks=[];pending={};ret_hooks=[];records=[]
def entered(mode):
 def cb(_):
  if g.memory[0xc127]!=mode:return
  sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');site=(0,pc)
  assert mode not in pending
  pending[mode]=(g._cycles(),sp)
  def done(_):
   at,oldsp=pending.pop(mode);timing[mode].append(g._cycles()-at);assert g.register_file.SP==oldsp+2
  g.hook_register(*site,done,None);ret_hooks.append(site)
 return cb
for mode,name in[(0,'baseline'),(2,'reciprocal_asm'),(3,'reciprocal_lookup')]:
 z=sy['_'+name];site=(z>>16,z&65535);g.hook_register(*site,entered(mode),None);hooks.append(site)
for yaw in range(0,256,8):
 for col in range(20):
  d=denoms[yaw*20+col]
  if d<=0:continue
  r,s=coefficient(d)
  for plane in [1,64,512,4096,13107]:
   case=dict(yaw=yaw,col=col,plane=plane,denominator=d,costs={})
   for mode in[0,2,3]:
    g.memory[0xc120:0xc128]=list(struct.pack('<HHHB',plane,d,r,s)+bytes([mode]))
    if mode==3:g.memory[0xc124:0xc127]=[0x5a]*3
    g.memory[0xc12c:0xc12e]=[yaw,col]
    g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79
    bank_before=bytes(g.memory[0x4000:0x4020]);g.memory[0xc110]=1
    for _ in range(20):
     g.tick(1,False)
     if g.memory[0xc110]==165:break
    else:raise AssertionError(('timeout',yaw,col,plane,mode))
    q=int.from_bytes(g.memory[0xc128:0xc12a],'little')
    assert q==expected(plane,d),(case,mode,q,expected(plane,d))
    if mode==3:assert bytes(g.memory[0xc124:0xc127])==struct.pack('<HB',r,s)
    assert (g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
    assert bytes(g.memory[0x4000:0x4020])==bank_before
    assert not pending
    case['costs'][mode]=timing[mode][-1];g.hook_deregister(*ret_hooks.pop())
   records.append(case)
for h in hooks:g.hook_deregister(*h)
g.stop(save=False)
valid=[r for r in records if r['plane']*20480//r['denominator']<32768]
result=dict(status='PASS',table_bytes=len(data),table_sha256=hashlib.sha256(data).hexdigest(),rom_sha256=hashlib.sha256(raw).hexdigest(),native_inputs=len(records),native_returns=len(records)*3,
 stats={str(k):dict(calls=len(v),median=statistics.median(v),total=sum(v),mean=statistics.mean(v))for k,v in timing.items()},
 valid_stats={str(k):dict(calls=len(valid),median=statistics.median(r['costs'][k]for r in valid),total=sum(r['costs'][k]for r in valid))for k in timing},
 actual_lookup_index_and_restore_included=True,SP_scratch_and_ROM_window_canaries_preserved=True,
 scope=__doc__,limitations=['Standalone kernel uses caller-staged plane/denominator and yaw/col. No full renderer timing, actor/gameplay timing or perceptual sound proof.','Source copy_rom upper-bank path re-enables interrupts by contract; native standalone has no active timer/LCD sources. Full-ROM PCM stress still required.'],records=records)
(OUT/'report.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items()if k!='records'},indent=2))
