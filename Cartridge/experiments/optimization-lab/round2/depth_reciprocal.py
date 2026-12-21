"""Exact bounded axial-depth reciprocal experiment; native kernel, not FPS.

Axis planes have P>0, P*5<=65535, N=(P*5)<<12 and a positive16-bit
denominator. Reject overflow before approximation: (P*5)>>3 >= D iff
N/D >=32768. Normalize D to [32768,65535], use floor((2**31-1)/Dn),
and correct the under-estimate once with an exact product comparison.
The valid quotient's approximation error is strictly less than one.
"""
from pathlib import Path
import hashlib,json,random,re,statistics,subprocess
import numpy as np
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-reciprocal'
OUT.mkdir(parents=True,exist_ok=True)

def coefficient(d):
    shift=16-int(d).bit_length()
    return ((1<<31)-1)//(d<<shift),19-shift

def expected(p,d):
    return min(32768,max(1,(p*20480)//d))

def main():
    # Dense denominator domain plus quotient boundary and rounding probes.
    rng=random.Random(0x51d)
    cases=set()
    qs=[1,2,31,63,127,255,287,288,289,1023,4095,16383,32767,32768]
    for d in range(1,65536):
        for q in qs:
            p=(q*d)//20480
            for p1 in [p,p+1]:
                if 1<=p1<=13107:cases.add((p1,d))
    for _ in range(30000):cases.add((rng.randrange(1,13108),rng.randrange(1,65536)))
    a=np.asarray(sorted(cases),dtype=np.int64);p=a[:,0];d=a[:,1]
    shifts=np.asarray([16-int(x).bit_length() for x in d],dtype=np.int64)
    r=((1<<31)-1)//(d<<shifts);n=p*20480
    estimates=(p*5*r)>>(19-shifts)
    corrected=estimates+((estimates+1)*d<=n)
    want=np.minimum(32768,np.maximum(1,n//d))
    got=np.where((p*5>>3)>=d,32768,np.maximum(1,corrected))
    assert np.array_equal(got,want)
    good=n//d<32768
    assert np.max((n//d-estimates)[good])<=1
    kernel=r'''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#define NAKED __naked
#include "shore_divide.inc"
static uint32_t multiply_u16(uint16_t a,uint16_t b) NAKED {
 a;b;
 __asm
 ld hl,#0
 ld a,#16
58001$:
 bit 0,c
 jr z,58002$
 add hl,de
 jr 58003$
58002$:
 or a
58003$:
 rr h
 rr l
 rr b
 rr c
 dec a
 jr nz,58001$
 ld d,h
 ld e,l
 ret
 __endasm;
}
uint16_t baseline(void){
 uint16_t staged=*(uint16_t*)0xc120*5u;
 uint32_t numerator=staged;
 numerator<<=12;
 *(uint32_t*)0xaf20=numerator;
 *(uint32_t*)0xaf24=*(uint16_t*)0xc122;
 int32_t q=shore_divide();
 if(q<1)return 1;
 if(q>32767)return 32768;
 return(uint16_t)q;
}
uint16_t reciprocal(void){
 uint16_t p5=*(uint16_t*)0xc120*5u,d=*(uint16_t*)0xc122;
 if ((p5>>3)>=d)return 32768;
 uint32_t product=multiply_u16(p5,*(uint16_t*)0xc124);
 uint8_t shift=*(uint8_t*)0xc126;
 if(shift>=16){product>>=16;shift-=16;}
 product>>=shift;
 uint16_t q=(uint16_t)product;
 if(multiply_u16(q+1u,d)<=((uint32_t)p5<<12))++q;
 if(!q)return 1;
 return q;
}
void main(void){__asm ld sp,#0xcff0 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc110=113;
 while(1)if(*(volatile uint8_t*)0xc110==1){
 if(*(uint8_t*)0xc127) *(uint16_t*)0xc128=reciprocal();
 else *(uint16_t*)0xc128=baseline();
 *(volatile uint8_t*)0xc110=165;}}
'''
    asm=Path(__file__).with_name('depth_reciprocal_asm.inc').read_text()
    kernel=kernel.replace('void main(void){',asm+'\nvoid main(void){')
    kernel=kernel.replace('if(*(uint8_t*)0xc127) *(uint16_t*)0xc128=reciprocal();', 'if(*(uint8_t*)0xc127==2) *(uint16_t*)0xc128=reciprocal_asm();\n else if(*(uint8_t*)0xc127) *(uint16_t*)0xc128=reciprocal();')
    src=OUT/'probe.c';src.write_text(kernel);rom=OUT/'probe.gbc'
    lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')
    run=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000',
       '-I'+str(ROOT/'plugins/phobos/engine/include'),'-Wm-yt0x1e','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(src)],capture_output=True,text=True)
    (OUT/'compile.log').write_text(run.stdout+run.stderr);assert run.returncode==0,run.stderr
    sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
    g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
    for _ in range(400):
        g.tick(1,False)
        if g.memory[0xc110]==113:break
    else:raise AssertionError('boot')
    native=[tuple(map(int,a[i]))for i in np.linspace(0,len(a)-1,7000,dtype=int)]
    native += [(p,d)for p in [1,2,7,8,13,1023,6553,13107]for d in [1,2,3,7,8,15,16,255,256,8191,8192,16384,32768,65535]]
    timing={0:[],1:[],2:[]};ret_hooks=[];entry_sp={};pending={}
    def start(mode):
        def hook(_):
            entry_sp[mode]=g.register_file.SP
            sp=g.register_file.SP;pc=int.from_bytes(g.memory[sp:sp+2],'little');addr=(0,pc)
            pending[mode]=g._cycles()
            def done(_):
                timing[mode].append(g._cycles()-pending[mode]);assert g.register_file.SP==entry_sp[mode]+2
            g.hook_register(*addr,done,None);ret_hooks.append(addr)
        return hook
    for mode,name in [(0,'baseline'),(1,'reciprocal'),(2,'reciprocal_asm')]:g.hook_register(0,sy['_'+name]&65535,start(mode),None)
    for p,d in native:
        r,s=coefficient(d)
        for mode in [0,1,2]:
            g.memory[0xc120:0xc128]=list(p.to_bytes(2,'little')+d.to_bytes(2,'little')+r.to_bytes(2,'little')+bytes([s,mode]))
            g.memory[3,0xaf1f]=0xd3;g.memory[3,0xaf40]=0x79;g.memory[0xc110]=1
            for _ in range(20):
                g.tick(1,False)
                if g.memory[0xc110]==165:break
            else:raise AssertionError(('timeout',p,d,mode))
            q=int.from_bytes(g.memory[0xc128:0xc12a],'little')
            assert q==expected(p,d),(p,d,mode,q,expected(p,d),r,s)
            assert(g.memory[3,0xaf1f],g.memory[3,0xaf40])==(0xd3,0x79)
            g.hook_deregister(*ret_hooks.pop())
    g.stop(save=False)
    report=dict(scope=__doc__,host_cases=len(a),native_cases=len(native),status='PASS',
      source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
      baseline_median=statistics.median(timing[0]),reciprocal_median=statistics.median(timing[1]),
      baseline_total=sum(timing[0]),reciprocal_total=sum(timing[1]),
      asm_median=statistics.median(timing[2]),asm_total=sum(timing[2]),
      domain_groups={name:dict(cases=len(indices),baseline_median=statistics.median(timing[0][i]for i in indices),C_median=statistics.median(timing[1][i]for i in indices),asm_median=statistics.median(timing[2][i]for i in indices),baseline_total=sum(timing[0][i]for i in indices),C_total=sum(timing[1][i]for i in indices),asm_total=sum(timing[2][i]for i in indices))for name,indices in [('valid',[i for i,(p,d)in enumerate(native)if p*20480//d<32768]),('overflow',[i for i,(p,d)in enumerate(native)if p*20480//d>=32768])]},
      native_SP_and_scratch_canaries_preserved=True,
      limitation='Kernel uses pre-staged reciprocal/shift; ROM lookup and full drawing costs are excluded. Applies only to bounded axis planes, never unproved shifted diagonal divisors.')
    (OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
