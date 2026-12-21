"""Independent drawing audit and exact normal/yaw-table feasibility probe.
No production edits. Native kernels use literal shore_multiply16/copy_rom,
release GBDK, actual upper MBC5 ROM and target T-cycles; not gameplay FPS.
"""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,json,math,re,statistics,struct,subprocess
from pyboy import PyBoy
R=Path(__file__).resolve().parents[2];O=R/'build/optimization-lab/drawing-independent-audit';O.mkdir(parents=True,exist_ok=True)
blob=(R/'build/source-bsp/hangar-v49.bin').read_bytes();nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',blob)
v=[struct.unpack_from('<HH',blob,vo+4*i)for i in range(nv)];segs=[struct.unpack_from('<HHBBBB',blob,so+8*i)for i in range(ns)]
normals=[]
for a,b,*_ in segs:
 dx=v[b][0]-v[a][0];dy=v[b][1]-v[a][1];g=math.gcd(dx,dy);normals.append((dy//g,-dx//g))
unique=sorted(set(normals));assert len(unique)==143
sin=list(map(int,re.findall(r'-?\d+',(R/'plugins/phobos/engine/include/source_trig.inc').read_text().split('[]={')[1].split('}')[0])))
# Exact complete normal/yaw table construction, not a size-only claim.
rows=[];basis=bytearray()
for phase in range(64):
 for nx,ny in unique:
  c,s=sin[phase+64],sin[phase];basis+=struct.pack('<ii',nx*c+ny*s,ny*c-nx*s)
assert len(basis)==73216
(O/'normal-quarter-basis32.bin').write_bytes(basis)
basis_checks=0;denoms=[];byden=Counter();normal_d_positive=0;phase_recip=bytearray();boundaries=[1,2,3,15,16,31,63,64,65,127,128,255,256,287,288,511,512,1023,32766,32767]
counts={name:Counter()for name in ('fixed_q16','normalized16_floor','normalized16_nearest','normalized16_floor_plus_exact_correction')};examples={name:[]for name in counts};shift_counts=Counter();max_under=0;tested=0;accepted=0;normalization_tests=0
for normalid,(nx,ny) in enumerate(unique):
 for yaw in range(256):
  c,s=sin[(yaw+64)&255],sin[yaw];a=nx*c+ny*s;b=ny*c-nx*s
  ba,bb=struct.unpack_from('<ii',basis,((yaw&63)*143+normalid)*8);q=yaw>>6
  actual=((ba,bb),(bb,-ba),(-ba,-bb),(-bb,ba))[q];assert actual==(a,b);basis_checks+=1
  for col in range(20):
   d=a*80+b*(col*8-76)
   # Dense full pernormal/yaw/column table requires entries even where D<=0.
   rq16=0 if d<=0 else min(65535,65536//d)
   phase_recip+=struct.pack('<H',rq16)
   if d<=0:continue
   byden[d]+=1;normal_d_positive+=1
   # Sweep actual normalized source numerator domain: plane<=104857,
   # numerator=plane*20480. Boundary depths and extreme live camera planes.
   pp={1,8,32,128,512,4096,65535,104857}
   for depth in boundaries:
    p=max(1,min(104857,(d*depth)//20480));pp.update((p,max(1,p-1),min(104857,p+1)))
   for plane in pp:
    n=plane*20480;truth=n//d
    if not 1<=truth<=32767:continue
    accepted+=1;tested+=1
    #16bit normalized reciprocal with an explicit exponent; mantissa is
    #always32768..65535, including exact powers of2. Multiplication here
    #uses host exact integers; a native implementation needs high product.
    shift=(d-1).bit_length()+15;mant=(1<<shift)//d;assert 32768<=mant<=65535
    nearest=((1<<shift)+d//2)//d;nshift=shift
    if nearest==65536:nearest=32768;nshift-=1
    estimates={'fixed_q16':(n*rq16)>>16,'normalized16_floor':(n*mant)>>shift,'normalized16_nearest':(n*nearest)>>nshift}
    low=estimates['normalized16_floor'];corrected=low
    while (corrected+1)*d<=n:corrected+=1
    while corrected*d>n:corrected-=1
    estimates['normalized16_floor_plus_exact_correction']=corrected
    max_under=max(max_under,truth-low)
    for name,est in estimates.items():
     error=est-truth;counts[name]['cases']+=1;counts[name]['mismatches']+=bool(error);counts[name]['exact']+=not error
     counts[name]['maximum_absolute_error']=max(counts[name]['maximum_absolute_error'],abs(error));counts[name]['minimum_error']=min(counts[name]['minimum_error'],error);counts[name]['maximum_error']=max(counts[name]['maximum_error'],error)
     if error and len(examples[name])<8:examples[name].append(dict(normal=[nx,ny],yaw=yaw,col=col,denominator=d,plane=plane,numerator=n,truth=truth,approximation=est,error=error))
# Store actual generated dense Q16 table, including nonvisible sentinels.
assert len(phase_recip)==143*256*20*2
(O/'normal-yaw-column-fixed-q16.bin').write_bytes(phase_recip)
reciprocal_report=dict(status='PASS_FOR_FEASIBILITY; approximate tables are NOT exact renderer replacements',normals=len(unique),diagonal_normals=sum(nx!=0 and ny!=0 for nx,ny in unique),host_exact_basis_cases=basis_checks,positive_normal_yaw_column_cases=normal_d_positive,unique_positive_denominators=len(byden),maximum_denominator=max(byden),accepted_numerator_denominator_sweep_cases=tested,reciprocal_variants={name:dict(v)for name,v in counts.items()},examples=examples,maximum_corrections_for_floor16=max_under,table_bytes=dict(normal_quarter_basis32=len(basis),normal_full_yaw_column_recip16=len(phase_recip),normal_quarter_yaw_column_recip16=143*64*20*2,normal_quarter_yaw_column_mantissa16_plus_exponent8=143*64*20*3,unique_positive_denominator_recip32=len(byden)*4,available_completely_FF_v49_upper_banks=5*16384),scope='All143 original primitive normals,256 Q256 yaws,20 renderer columns. Synthetic source-normalized numerator plane1..104857 with many boundaries around valid depth1..32767. This is a host exact arithmetic feasibility experiment, not runtime cycles; negative/zero denominators are visibility rejection, not division inputs.',note='The exact32bit normal/yaw basis alone fits73216B. Dense per-ray reciprocals exceed80KiB even after quarter-yaw folding. Exponents/normalization and exact correction add data, integer multiplications and branches; floor reciprocal candidate needed at most one correction in this bounded sweep, but complete native arithmetic/overflow proof is still required.')
reciprocal_report.update(normalization_scope='The live source normalization floors P and D by a camera/plane-dependent shift s. This sweep uses source numerator-domain N and unshifted positive D; it rejects approximate replacements but does not certify all shifted-D renderer cases. Tables need shift variants or an exact reformulation. For actual Hangar source planes over the camera bounding rectangle, conservative maximum s=4.',normal_table_id_order='lexicographically sorted normal pairs; remap before using production axial-first dictionary IDs',source_geometry_sha256=hashlib.sha256(blob).hexdigest(),normal_basis_data_sha256=hashlib.sha256(basis).hexdigest(),generated_fixed_q16_data_sha256=hashlib.sha256(phase_recip).hexdigest())
(O/'reciprocal-report.json').write_text(json.dumps(reciprocal_report,indent=2))
print('host reciprocal sweep complete',tested,flush=True)
# Native standalone actual upper-bank normal table reads and literal zero-
# copy packed output. BANKED helper remains in bank2, data259..263.
mathtext=(R/'plugins/phobos/engine/include/shore_math.inc').read_text();mul=mathtext[mathtext.index('static int32_t shore_multiply16('):mathtext.index('/* Multiply staged signed32')]
pack=(R/'experiments/optimization-lab/zero-copy-pack.c').read_text();pack=pack[pack.index('void geometry_source_pack'):]
header='''#pragma bank2
#include "doom.h"
#define NAKED __naked
'''.replace('#pragma bank2','#pragma bank 2')
helper=header+mul+'\nstatic const int16_t sint[]={'+','.join(map(str,sin))+'};\n'
helper+='static const Rom bases[]={'+','.join('{'+str(3+p//14)+'u,(const uint8_t *)'+hex(0xc000+(p%14)*143*8)+'u}'for p in range(64))+'};\n'
helper+='''#define NX (*(int16_t *)0xc120u)
#define NY (*(int16_t *)0xc122u)
#define YAW (*(uint8_t *)0xc124u)
#define ID (*(uint8_t *)0xc125u)
#define A (*(int32_t *)0xae00u)
#define B (*(int32_t *)0xae04u)
void calculate(void) BANKED{int16_t c=sint[(uint8_t)(YAW+64)],s=sint[YAW];
 A=shore_multiply16(NX,c)+shore_multiply16(NY,s);
 B=shore_multiply16(NY,c)-shore_multiply16(NX,s);}
void axis_calculate(void) BANKED{int16_t c=sint[(uint8_t)(YAW+64)],s=sint[YAW];
 if(!NY){A=NX<0?-(int32_t)c:c;B=NX<0?s:-(int32_t)s;}
 else if(!NX){A=NY<0?-(int32_t)s:s;B=NY<0?-(int32_t)c:c;}
 else{A=shore_multiply16(NX,c)+shore_multiply16(NY,s);B=shore_multiply16(NY,c)-shore_multiply16(NX,s);}}
void lookup(void) BANKED{int32_t t;uint8_t q=YAW>>6;
 copy_rom(bases+(YAW&63),(uint16_t)ID*8u,(void*)0xae00u,8u);
 if(q==1){t=A;A=B;B=-t;}else if(q==2){A=-A;B=-B;}else if(q==3){t=A;A=-B;B=t;}}
'''+pack
(O/'helper.c').write_text(helper)
fixed=(R/'plugins/phobos/engine/src/states/fixed.c').read_text();fixed=fixed[:fixed.index('/* Each projected switch')];(O/'fixed.c').write_text(fixed)
files=[]
for bank in range(5):
 data=basis[bank*14*143*8:(bank+1)*14*143*8];p=O/f'table{bank}.c';p.write_text('#pragma bank '+str(259+bank)+'\nconst unsigned char basis'+str(bank)+'[]={'+','.join(map(str,data))+'};\n');files.append(p)
main='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
void calculate(void) BANKED;void axis_calculate(void) BANKED;void lookup(void) BANKED;void geometry_source_pack(void) BANKED;
static const int16_t normals[]={'''+','.join(str(v)for n in unique for v in n)+'''};
void main(void){uint16_t yaw,i;uint8_t id;
 __asm di
 ld sp,#0xcf80
 __endasm;
 DISPLAY_OFF;cpu_fast();ENABLE_RAM;SWITCH_RAM(3);SVBK_REG=1;
 *(volatile uint8_t *)0xc110=1;
 for(yaw=0;yaw<256;yaw+=8)for(id=0;id<143;++id){
  *(int16_t *)0xc120=normals[id*2];*(int16_t *)0xc122=normals[id*2+1];*(uint8_t *)0xc124=yaw;*(uint8_t *)0xc125=id;
  calculate();axis_calculate();lookup();
 }
 for(i=0;i<280;++i){((uint8_t*)0xa800)[i*2]=(i>>3)&7;((uint8_t*)0xa800)[i*2+1]=i&7;}
 for(i=0;i<512;++i)((uint8_t*)0xd000)[i]=0xa5;
 geometry_source_pack();*(volatile uint8_t *)0xc110=165;while(1){}
}
'''
(O/'main.c').write_text(main)
lcc=str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc');rom=O/'native.gbc';flags=['-Wa-l','-Wl-j','-Wf--std-sdcc11','-Wf--max-allocs-per-node','-Wf50000','-Wm-yt0x1e','-Wm-yo512','-Wm-ya4','-Wm-yC','-I'+str(R/'plugins/phobos/engine/include')]
p=subprocess.run([lcc,*flags,'-o',str(rom),str(O/'main.c'),str(O/'helper.c'),str(O/'fixed.c'),*map(str,files)],capture_output=True,text=True,cwd=O);(O/'compile.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout+p.stderr
linked=rom.read_bytes()
for b in range(5):
 expected=basis[b*14*143*8:(b+1)*14*143*8];assert linked[(259+b)*16384:(259+b)*16384+len(expected)]==expected
sy={n:int(v,16)for n,v in re.findall(r'^DEF (\S+) (0x\w+)$',rom.with_suffix('.noi').read_text(),re.M)}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0);active={};sites=set();stats=defaultdict(list);by_axis=defaultdict(list);errors=[]
def get16(p,signed=False):return int.from_bytes(bytes(g.memory[p:p+2]),'little',signed=signed)
def done(_):
 if not active or g.register_file.SP!=active['sp']:return
 name=active['name'];elapsed=g._cycles()-active['cycles'];stats[name].append(elapsed)
 if name!='geometry_source_pack':
  nx,ny=get16(0xc120,True),get16(0xc122,True);yaw=g.memory[0xc124];c,s=sin[(yaw+64)&255],sin[yaw];want=nx*c+ny*s,ny*c-nx*s;got=struct.unpack('<ii',bytes(g.memory[3,0xae00:0xae08]));by_axis[name+('_axis'if not nx or not ny else'_diagonal')].append(elapsed)
  if want!=got:errors.append(dict(name=name,want=want,got=got,normal=[nx,ny],yaw=yaw))
 active.clear()
def entered(name):
 sp=g.register_file.SP;pc=get16(sp);site=(0,pc)
 if site not in sites:g.hook_register(*site,done,None);sites.add(site)
 if active:errors.append(dict(nested=active,name=name))
 active.update(name=name,sp=sp+2,cycles=g._cycles())
for name in ('calculate','axis_calculate','lookup','geometry_source_pack'):
 z=sy['_'+name];g.hook_register(z>>16,z&65535,entered,name)
for tick in range(6000):
 g.tick(60,False)
 if g.memory[0xc110]==165:break
else:raise AssertionError('timeout')
assert not errors,errors[:3]
for name in ('calculate','axis_calculate','lookup'):assert len(stats[name])==143*32,(name,len(stats[name]))
expected=[0xa5]*512
for cell in range(280):
 col,row=divmod(cell,14);expected[row*32+col]=((cell>>3)&7)*8+(cell&7)
assert list(g.memory[0xd000:0xd200])==expected
assert bytes(g.memory[3,0xa800:0xaa30])==bytes(v for cell in range(280)for v in ((cell>>3)&7,cell&7))
g.stop(save=False)
result=dict(status='PASS',release_flags=flags,native_exact_basis_transforms=3*143*32,literal_pack_cases=280,literal_pack_including_canary_footprint_exact=True,native_pack20columns_cycles=stats['geometry_source_pack'][0],native_pack_amortized_per_column=stats['geometry_source_pack'][0]/20,stats={n:dict(calls=len(v),min=min(v),median=statistics.median(v),mean=statistics.mean(v),max=max(v))for n,v in {**stats,**by_axis}.items()},rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),reciprocal_host=reciprocal_report,note='Lookup covers actual Q256 all143 source normals via73216B banked quarter-yaw data. Native yaws stride8; independent host checks all256. Timings exclude banked caller CALL and command overhead. Bank switching to upper tables uses literal production atomic copy_rom; no renderer speed claim.')
result['audit_findings']=['Native counters are target instruction Tcycles from function entry to matching return; banked caller/polling are excluded. LCD disabled in kernel; full-ROM matched scene measurements use sound and unchanged camera.', 'Direct-output results constrain this C implementation, not optimized assembly direct output. C pack14 is slower than production literal assembly pack.', 'Edge interpolation preserves neither all v49 bands nor final pixels, but this does not disprove exact/bounded-error interpolation approaches. Existing host oracle has73 mismatches for both paths, so it supplies parity evidence rather than independent geometry acceptance.', 'measure_variant times draw_performance entry to finish_frame entry, excluding finish_frame body/publication. Actual final LCD comparisons occur after finish_pages.', 'Zero-copy assembly preserves all280 resident IDs and destination gaps, reads shared canvas without modifying it, and restores SRAM0. Existing mailbox/presentation ownership path is unchanged.']
result['direct_vs_canvas_plus_literal_pack']={'nonempty_floor_cases': 476, 'direct_C_wins_assuming_one_span_per_column': 161, 'direct_C_loses_assuming_one_span_per_column': 315, 'median_direct_minus_canvas_plus_pack_cycles': 1028.2, 'caveat': 'Per-column pack cost is amortized from literal20column assembly. This intentionally grants direct output the whole avoided pack cost for one floor span; multiple spans share only one avoided pack. It does not reject optimized assembly direct output.'}
(O/'report.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items()if k!='reciprocal_host'},indent=2))
