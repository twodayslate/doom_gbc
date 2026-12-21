"""Native SM83 endpoint-visibility helper exactness and ABI checks."""
from pathlib import Path
import hashlib,itertools,json,random,struct,subprocess
from pyboy import PyBoy
R=Path(__file__).resolve().parents[3];O=R/'build/optimization-lab/round2/stairs/kernel';O.mkdir(parents=True,exist_ok=True)
s=(R/'experiments/optimization-lab/round2/stairs_zero_near.c').read_text();start=s.index('static uint8_t near_edge_visible(');end=s.index('static uint8_t project_segment(',start);helper=s[start:end]
(O/'probe.c').write_text('''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define NAKED __naked
'''+helper+'''
static uint16_t sp(void) __naked{__asm ldhl sp,#2
 ld c,l
 ld b,h
 ret
 __endasm;}
void main(void){__asm ld sp,#0xcff0 __endasm;DISPLAY_OFF;cpu_fast();*(uint8_t*)0xc110=113;while(1)if(*(volatile uint8_t*)0xc110==1){*(uint16_t*)0xc118=sp();*(uint8_t*)0xc11c=_current_bank;*(uint8_t*)0xc128=near_edge_visible();*(uint8_t*)0xc11d=_current_bank;*(uint16_t*)0xc11a=sp();*(volatile uint8_t*)0xc110=165;}}
''')
L=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');rom=O/'probe.gbc';q=subprocess.run([L,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(O/'probe.c')],capture_output=True,text=True);(O/'compile.log').write_text(q.stdout+q.stderr);assert q.returncode==0,q.stderr
edge=[-2147483648,-65536,-256,-1,0,1,256,65536,2147483647];cases=list(itertools.product(edge,repeat=4));rng=random.Random(0x50a);cases +=[(rng.randrange(-2147483648,2147483648),rng.randrange(-2147483648,2147483648),rng.randrange(-2147483648,2147483648),rng.randrange(-2147483648,2147483648))for _ in range(1000)]
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
for i,(az,bz,al,bl)in enumerate(cases):
 g.memory[0xd270:0xd28c]=bytes([0x7d]*28);g.memory[0xd274:0xd27c]=struct.pack('<ii',az,al);g.memory[0xd282:0xd28a]=struct.pack('<ii',bz,bl);before=bytes(g.memory[0xd270:0xd28c]);g.memory[0xc110]=1
 for _ in range(3):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',i))
 expected=az>0 or bz>0 or(az==bz==0 and min(al,bl)<=0<=max(al,bl))
 assert bool(g.memory[0xc128])==expected,(i,az,bz,al,bl,g.memory[0xc128],expected)
 assert bytes(g.memory[0xd270:0xd28c])==before
 assert g.memory[0xc118:0xc11a]==g.memory[0xc11a:0xc11c]and g.memory[0xc11c]==g.memory[0xc11d]
g.stop(save=False);j=dict(scope=__doc__,status='PASS',cases=len(cases),source_sha256=hashlib.sha256(helper.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),caller_SP_ROMbank_and_input_canaries_preserved=True,release_flags=['std-sdcc11','max-allocs-per-node50000']);(O/'report.json').write_text(json.dumps(j,indent=2)+'\n');print(json.dumps(j))
