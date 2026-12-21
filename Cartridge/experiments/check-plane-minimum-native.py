"""Compare a bounded native saturated quotient with independent native division.

Exercises denominator/quotient thresholds, 32-bit extremes, randomized inputs,
input and neighboring SRAM canaries, and records emulated CPU cycles.
No game renderer source is modified.
"""
from pathlib import Path
import subprocess,re,json,hashlib,statistics
root=Path(__file__).resolve().parents[1];out=root/'build/edge-join-audit/plane-minimum-native';out.mkdir(exist_ok=True)
native=r'''
/* Exact saturated quotient: six greedy bits cover min(scale/depth,63).
   Only values0..56 remain unsaturated. AFC8..CB=scale, AFCC..CE=shifted
   divisor, AFCF=quotient, AFD5=bit count. DE=depth, returnA=LCDrow. */
uint8_t candidate_minimum(uint16_t depth) __naked {
 depth;
 __asm
    ld a,d
    or e
    jp z,55309$
    ld b,#0
    .rept 5
        sla e
        rl d
        rl b
    .endm
    ld hl,#0xafcc
    ld a,e
    ld (hl+),a
    ld a,d
    ld (hl+),a
    ld a,b
    ld (hl+),a
    xor a
    ld (hl),a
    ld a,#6
    ld (#0xafd5),a
    ld hl,#0xafc8
    ld a,(hl+)
    ld c,a
    ld a,(hl+)
    ld b,a
    ld a,(hl+)
    ld e,a
    ld d,(hl)
55300$:
    ld a,d
    or a
    jr nz,55303$
    ld hl,#0xafce
    ld a,e
    cp (hl)
    jr c,55304$
    jr nz,55303$
    dec l
    ld a,b
    cp (hl)
    jr c,55304$
    jr nz,55303$
    dec l
    ld a,c
    cp (hl)
    jr c,55304$
55303$:
    ld hl,#0xafcc
    ld a,c
    sub (hl)
    ld c,a
    inc l
    ld a,b
    sbc (hl)
    ld b,a
    inc l
    ld a,e
    sbc (hl)
    ld e,a
    ld a,d
    sbc #0
    ld d,a
    scf
    jr 55305$
55304$:
    or a
55305$:
    ld hl,#0xafcf
    rl (hl)
    dec l
    srl (hl)
    dec l
    rr (hl)
    dec l
    rr (hl)
    ld hl,#0xafd5
    dec (hl)
    jr nz,55300$
    ld a,(#0xafcf)
    cp #57
    jr nc,55309$
    or a
    jr z,55308$
    add #55
    ret
55308$:
    ld a,#56
    ret
55309$:
    ld a,#112
    ret
 __endasm;
}
'''
source=r'''#include <gb/gb.h>
#include <stdint.h>
#define SCALE (*(uint32_t*)0xafc8u)
'''+native+r'''
uint8_t reference_minimum(uint16_t depth) {
 if(!depth)return112;
 uint32_t quotient=SCALE/depth;
 return quotient<1u?56:quotient>=57u?112:55u+(uint8_t)quotient;
}
static uint16_t seed=0x51a3,cases=0;
static uint16_t random16(void){seed=seed*25173u+13849u;return seed;}
static void check(uint32_t scale,uint16_t depth){
 SCALE=scale;*(uint8_t*)0xafc7u=0xa5;*(uint8_t*)0xafd4u=0x55;*(uint8_t*)0xafd6u=0xaa;*(uint8_t*)0xafd7u=0xbb;*(uint8_t*)0xafd8u=0xcc;
 uint8_t old=reference_minimum(depth),new=candidate_minimum(depth);
 if(old!=new || SCALE!=scale || *(uint8_t*)0xafc7u!=0xa5 || *(uint8_t*)0xafd4u!=0x55 || *(uint8_t*)0xafd6u!=0xaa || *(uint8_t*)0xafd7u!=0xbb || *(uint8_t*)0xafd8u!=0xcc){*(uint32_t*)0xcfe0u=scale;*(uint16_t*)0xcfe4u=depth;*(uint16_t*)0xcfe6u=cases;*(uint8_t*)0xcfe8u=old;*(uint8_t*)0xcfe9u=new;*(volatile uint8_t*)0xcff0u=2;while(1);}
 ++cases;
}
static const uint16_t depths[]={0,1,2,3,7,16,31,255,256,1020,1021,2048,32768,65535};
void main(void){
 disable_interrupts();ENABLE_RAM;SWITCH_RAM(3);*(volatile uint8_t*)0xcff0u=1;
 for(uint8_t d=0;d<14;++d)for(uint8_t q=0;q<71;++q)for(int8_t delta=-1;delta<=1;++delta)check((uint32_t)depths[d]*q+delta,depths[d]);
 for(uint16_t i=0;i<1024;++i){uint16_t depth=random16();check((uint32_t)depth*(random16()%64)+(random16()%(depth?depth:1)),depth);}
 for(uint16_t i=0;i<512;++i){uint32_t scale=((uint32_t)random16()<<16)|random16();check(scale,random16());}
 *(uint16_t*)0xcff1u=cases;*(volatile uint8_t*)0xcff0u=165;while(1);
}
'''
source=source.replace('return112','return 112')
p=out/'adapter.c';p.write_text(source);rom=p.with_suffix('.gbc');lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');subprocess.run([lcc,'-Wl-m','-Wl-j','-Wm-yt0x1E','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(p)],check=True)
from pyboy import PyBoy
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0);syms={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) 0x([0-9A-Fa-f]+)$',rom.with_suffix('.noi').read_text(),re.M)};costs={'candidate':[],'reference':[]};pending={};registered=set()
def leave(ret):
 name,cycles=pending.pop(ret);costs[name].append(g._cycles()-cycles)
def enter(name):
 sp=g.register_file.SP;ret=g.memory[sp]+256*g.memory[sp+1];pending[ret]=(name,g._cycles())
 if ret not in registered:g.hook_register(0,ret,leave,ret);registered.add(ret)
for name in costs:g.hook_register(0,syms['_'+name+'_minimum'],enter,name)
for f in range(10000):
 g.tick(1,False)
 if g.memory[0xcff0]in(165,2):break
status=g.memory[0xcff0];result={'status':status,'cases':int.from_bytes(bytes(g.memory[0xcff1:0xcff3]),'little'),'failure':list(g.memory[0xcfe0:0xcfea])if status!=165 else None,'source_sha256':hashlib.sha256(native.encode()).hexdigest(),'cycles':{k:dict(calls=len(v),min=min(v),mean=sum(v)/len(v),median=statistics.median(v),max=max(v))for k,v in costs.items()},'ticks':f};(out/'report.json').write_text(json.dumps(result,indent=2));(out/'candidate.inc').write_text(native);print(json.dumps(result,indent=2));g.stop(save=False);assert status==165
