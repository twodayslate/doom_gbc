"""Check the production SM83 bitmap leaf against sealed-border semantics.

This isolated ROM tests the real SRAM bank, byte strides, untouched bytes,
stack balance, and CPU cost. It does not replace full-ROM visual validation.
"""
import argparse, hashlib, json, re, subprocess
from pathlib import Path
from pyboy import PyBoy

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,default=ROOT/'build/fps-audit/bitmap-native')
a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
source=ROOT/'plugins/phobos/engine/src/states/opaque_cells.c'
s=source.read_text();begin=s.index('static void store_opaque_bitmap(')
end=s.index('\n}\n',begin)+3;leaf=s[begin:end]
head='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define BX (*(uint8_t*)0xaf94u)
#define BY (*(uint8_t*)0xaf95u)
#define ROW (*(uint8_t*)0xaf60u)
#define VALUE (*(uint8_t*)0xaf6au)
#define HEADERS ((uint8_t*)0xaf70u)
#define OPAQUE_BITMAP ((uint8_t*)0xa400u)
'''
legacy='''static void legacy(void) {
 for(ROW=0;ROW<8;++ROW){
 VALUE=HEADERS[2u*ROW];
 if(!BX) VALUE&=254;
 if(BX==7) VALUE&=127;
 if((!BY&&!ROW)||(BY==7&&ROW==7)) VALUE=0;
 OPAQUE_BITMAP[64u*BY+8u*ROW+BX]=VALUE;
 }}
'''
main='''void main(void){DISPLAY_OFF;ENABLE_RAM;SWITCH_RAM(3);
 *(volatile uint8_t*)0xc110=0x71;
 for(;;)if(*(volatile uint8_t*)0xc110==1){
 if(*(uint8_t*)0xc111)store_opaque_bitmap();else legacy();
 *(volatile uint8_t*)0xc110=0xa5;
 }}
'''
(out/'probe.c').write_text(head+leaf+legacy+main)
lcc=Path.home()/'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc'
rom=out/'probe.gbc'
r=subprocess.run([str(lcc),'-Wl-j','-Wf--std-sdcc11','-Wf--opt-code-speed',
 '-Wm-yt0x1E','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(out/'probe.c')],capture_output=True,text=True)
(out/'compile.log').write_text(r.stdout+r.stderr)
if r.returncode:raise RuntimeError(r.stderr)
symbols={n:int(v,16)for n,v in re.findall(r'^DEF (\S+) (0x\w+)$',(out/'probe.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null',sound_emulated=False);g.set_emulation_speed(0)
timings={};active={};returns=set()
def exited(pc):
 key=(pc,g.register_file.SP)
 if key in active:
  name,cycles,sp=active.pop(key);timings.setdefault(name,[]).append(g._cycles()-cycles)
  assert g.register_file.SP==sp+2
def entered(name):
 sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little')
 if pc not in returns:g.hook_register(0,pc,exited,pc);returns.add(pc)
 active[(pc,sp+2)]=(name,g._cycles(),sp)
for name in ('_store_opaque_bitmap','_legacy'):
 if name not in symbols:
  # Static entry names can be omitted from NOI; unique CALL sites in main
  # and the literal leaf prologue still authenticate their exact targets.
  data=rom.read_bytes();mainat=symbols['_main'];body=data[mainat:mainat+180]
  targets=[int.from_bytes(body[m.start()+1:m.start()+3],'little') for m in re.finditer(b'\xcd..',body,re.S)]
  if name=='_store_opaque_bitmap':
   candidates=[i for i in targets if data[i:i+3]==bytes.fromhex('fa95af')]
  else:
   candidates=[i for i in targets if data[i:i+4]==bytes.fromhex('2160af36') or data[i:i+3]==bytes.fromhex('2160af')]
  assert len(set(candidates))==1,(name,targets,candidates)
  symbols[name]=candidates[0]
 g.hook_register(0,symbols[name],entered,name)
try:
 for _ in range(300):
  g.tick(1,False)
  if g.memory[0xc110]==0x71:break
 else:raise AssertionError('boot')
 count=0
 for by in range(8):
  for bx in range(8):
   for seed in range(256):
    headers=bytes(v for row in range(8)for v in ((seed+row*37)&255,(seed^row^0xa5)&255))
    base=bytes((i*29+seed*17)&255 for i in range(514))
    expected=bytearray(base)
    for row in range(8):
     value=headers[row*2]
     if bx==0:value&=254
     if bx==7:value&=127
     if (by==0 and row==0)or(by==7 and row==7):value=0
     expected[1+by*64+row*8+bx]=value
    for version in (0,1):
     g.memory[3,0xa3ff:0xa601]=list(base)
     g.memory[3,0xaf70:0xaf80]=list(headers)
     g.memory[3,0xaf94:0xaf96]=[bx,by]
     g.memory[0xc111]=version;g.memory[0xc110]=1
     for _ in range(5):
      g.tick(1,False)
      if g.memory[0xc110]==0xa5:break
     else:raise AssertionError('timeout')
     actual=bytes(g.memory[3,0xa3ff:0xa601])
     assert actual==expected,(version,bx,by,seed)
     assert bytes(g.memory[3,0xaf70:0xaf80])==headers
     assert g.memory[3,0xaf94:0xaf96]==[bx,by]
    count+=1
 report=dict(cases=count,passed=True,production_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),leaf_sha256=hashlib.sha256(leaf.encode()).hexdigest(),isolated_rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),cycles={name:dict(calls=len(v),mean=sum(v)/len(v),minimum=min(v),maximum=max(v))for name,v in timings.items()},notes='Both literal legacy C and literal production assembly match independent sealed-border bytes, including every untouched byte and guards; no PCM in this isolated cost measurement.')
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
finally:g.stop(save=False)
