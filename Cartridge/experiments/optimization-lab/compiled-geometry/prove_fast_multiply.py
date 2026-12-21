"""Native SM83 exactness/ABI proof for lab source0/±1 specialization."""
from pathlib import Path
import hashlib,json,random,subprocess
from pyboy import PyBoy
R=Path(__file__).resolve().parents[3];O=R/'build/optimization-lab/fast-multiply-proof';O.mkdir(exist_ok=True);S=R/'experiments/optimization-lab/compiled-geometry/source_multiply16.inc'
(O/'helper.c').write_text('#pragma bank 2\n#include <gb/gb.h>\n#include <stdint.h>\n#define NAKED __naked\n#include "shore_math.inc"\n'+S.read_text()+'\nint32_t adapter(int16_t x,int16_t y) BANKED{return source_multiply16(x,y);}\n')
(O/'main.c').write_text('''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
int32_t adapter(int16_t,int16_t) BANKED;
static uint16_t sp(void) __naked{__asm ldhl sp,#2
 ld c,l
 ld b,h
 ret
 __endasm;}
void main(void){__asm ld sp,#0xcff0 __endasm;DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=0x71;while(1)if(*(volatile uint8_t*)0xc110==1){*(uint16_t*)0xc118=sp();*(uint8_t*)0xc11c=_current_bank;*(int32_t*)0xc128=adapter(*(int16_t*)0xc120,*(int16_t*)0xc122);*(uint8_t*)0xc11d=_current_bank;*(uint16_t*)0xc11a=sp();*(volatile uint8_t*)0xc110=165;}}
''')
L=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');rom=O/'probe.gbc';q=subprocess.run([L,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-I'+str(R/'plugins/phobos/engine/include'),'-o',str(rom),str(O/'main.c'),str(O/'helper.c')],capture_output=True,text=True);(O/'compile.log').write_text(q.stdout+q.stderr);assert q.returncode==0,q.stderr
rng=random.Random(0x49fa);edge=[-32768,-32767,-1024,-304,-256,-255,-1,0,1,255,256,304,1024,32766,32767];cases=[(x,y)for x in edge for y in edge]+[(rng.choice([-1,0,1]),y)for y in range(-32768,32768,31)]+[(rng.randrange(-32768,32768),rng.randrange(-32768,32768))for _ in range(5000)]
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(400):
 g.tick(1,False)
 if g.memory[0xc110]==113:break
else:raise AssertionError('boot')
for i,(x,y)in enumerate(cases):
 g.memory[0xc120:0xc124]=x.to_bytes(2,'little',signed=True)+y.to_bytes(2,'little',signed=True);g.memory[3,0xafee]=0xd3;g.memory[3,0xaff0]=0x7d;g.memory[0xc110]=1
 for _ in range(3):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',i))
 got=int.from_bytes(g.memory[0xc128:0xc12c],'little',signed=True);assert got==x*y,(i,x,y,got)
 assert g.memory[0xc118:0xc11a]==g.memory[0xc11a:0xc11c]and g.memory[0xc11c]==g.memory[0xc11d]
 assert(g.memory[3,0xafee],g.memory[3,0xaff0])==(0xd3,0x7d)
g.stop(save=False);j=dict(scope=__doc__,status='PASS',cases=len(cases),source_sha256=hashlib.sha256(S.read_bytes()).hexdigest(),ROM_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),caller_SP_ROMbank_canaries_preserved=True,release_flags=['std-sdcc11','max-allocs-per-node50000'])
(O/'report.json').write_text(json.dumps(j,indent=2)+'\n');print(json.dumps(j))
