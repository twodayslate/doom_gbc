from pathlib import Path
import re,json,subprocess,hashlib,random
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[1];E=ROOT/'plugins/phobos/engine';out=ROOT/'build/edge-join-audit/plane-source-material-native-v17';out.mkdir(parents=True,exist_ok=True)
s=(E/'src/states/plane_upper_anchors.c').read_text();fixed=(E/'src/states/fixed.c').read_text();h=(E/'include/plane_surfaces.inc').read_text();perf=(E/'src/states/performance.c').read_text()
def function(text,name):
 start=text.index(name+'(');start=text.rfind('\n',0,start)+1;br=text.index('{',start);level=1;i=br+1
 while level:
  level+=(text[i]=='{')-(text[i]=='}');i+=1
 return text[start:i]
stage=function(s,'stage_source_plane_surface');apply=function(s,'apply_source_upper_anchor');copy=function(fixed,'copy_rom');fetch=function(perf,'fetch_surface')
# Literal functions and literal production descriptor data, including true upper MBC5 atomic reader.
head='#include <gb/gb.h>\n#include <stdint.h>\n#include <string.h>\ntypedef struct{uint8_t bank;const uint8_t *ptr;}Rom;\n'
banked=out/'banked.c';banked.write_text('#pragma bank 1\n'+head+'#include "plane_surfaces.inc"\nvoid copy_rom(const Rom*,uint16_t,void*,uint16_t) NONBANKED;\n'+stage+'\n'+apply+'\n'+fetch+'\nvoid test_fetch(void) BANKED NAKED { __asm\n ld de,#0x1234\n call _fetch_surface\n ret\n __endasm; }\n')
data=out/'data.c';data.write_text('#pragma bank 502\n#include <stdint.h>\n#define PLANE_SURFACES_FAR\n#include "plane_surfaces.inc"\n')
aux=out/'aux.c';aux.write_text((E/'src/data/plane_aux_art.c').read_text())
main=out/'main.c';main.write_text(head+copy+'''
void stage_source_plane_surface(uint8_t,uint8_t,uint8_t) BANKED;
void apply_source_upper_anchor(void) BANKED;
void test_fetch(void) BANKED;
static void snapshot(uint16_t address){uint8_t *p=(uint8_t*)address;p[0]=*(uint8_t*)0xffb8;p[1]=*(uint8_t*)0xffbb;p[2]=*(uint8_t*)0xffba;p[3]=*(uint8_t*)0xffdb;p[4]=*(uint8_t*)0xd41a;}
static void offer(uint8_t lower,uint16_t address){*(uint8_t*)0xffb8=201;*(uint8_t*)0xffbb=37;*(uint8_t*)0xffba=0xa5;*(uint8_t*)0xffdb=17;*(uint8_t*)0xffd5=lower;*(uint8_t*)0xd41a=1;apply_source_upper_anchor();snapshot(address);}
void main(void){__asm ld sp,#0xcff0 __endasm;ENABLE_RAM;SWITCH_RAM(3);*(uint8_t*)0xc600=0x71;while(1)if(*(uint8_t*)0xc600==1){
*(uint8_t*)0xd414=*(uint8_t*)0xc605;*(uint8_t*)0xd41a=0;*(uint8_t*)0xd41b=255;
if(*(uint8_t*)0xc604==2){
*(uint8_t*)0xffde=255;*(uint8_t*)0xffdf=255;*(uint8_t*)0xffdb=255;*(uint8_t*)0xffda=1;
test_fetch();snapshot(0xc680);*(uint8_t*)0xd415=88;*(uint8_t*)0xd416=199;*(uint8_t*)0xd417=77;*(uint8_t*)0xd418=188;*(uint8_t*)0xd419=3;*(uint8_t*)0xd414=48;*(uint8_t*)0xd41a=1;*(uint8_t*)0xffd5=1;apply_source_upper_anchor();snapshot(0xc688);
test_fetch();snapshot(0xc690);*(uint8_t*)0xd414=64;*(uint8_t*)0xd40d=184;*(uint8_t*)0xd41a=1;apply_source_upper_anchor();snapshot(0xc698);test_fetch();snapshot(0xc6a0);
}else if(*(uint8_t*)0xc604==3){*(uint8_t*)0xd415=*(uint8_t*)0xc601;*(uint8_t*)0xd416=*(uint8_t*)0xc606;*(uint8_t*)0xd419=*(uint8_t*)0xc602;*(uint8_t*)0xffb8=201;*(uint8_t*)0xffbb=37;*(uint8_t*)0xffba=0xa5;*(uint8_t*)0xffdb=17;*(uint8_t*)0xffd5=*(uint8_t*)0xc607;*(uint8_t*)0xd41a=2;apply_source_upper_anchor();snapshot(0xc630);apply_source_upper_anchor();snapshot(0xc638);
}else if(*(uint8_t*)0xc604==0){stage_source_plane_surface(*(uint8_t*)0xc601,*(uint8_t*)0xc602,*(uint8_t*)0xc603);memcpy((void*)0xc620,(void*)0xd414,8);offer(1,0xc630);offer(0,0xc638);}
else{*(uint8_t*)0xd40d=*(uint8_t*)0xc606;offer(*(uint8_t*)0xc607,0xc630);apply_source_upper_anchor();snapshot(0xc638);}
*(uint8_t*)0xc640=SVBK_REG;*(uint8_t*)0xc641=*(uint8_t*)0xff90;*(uint8_t*)0xc600=165;}}
''')
rom=out/'adapter.gbc';subprocess.run([str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc'),'-debug','-Wl-j','-Wm-yt0x1E','-Wm-yo512','-Wm-ya4','-Wm-yC','-I'+str(E/'include'),'-o',str(rom),str(main),str(banked),str(data),str(aux)],check=True)
blob=bytes(map(int,re.search(r'plane_surface_data\[\]=\{(.*?)\};',h,re.S)[1].replace('\n','').split(',')))
counts=list(map(int,re.search(r'plane_surface_counts\[9\]=\{(.*?)\}',h)[1].split(',')))
maps=[(int(bank)+256,int(ptr,16))for bank,ptr in re.findall(r'\{(\d+),\(const uint8_t \*\)0x([0-9a-f]+)\}',h)]
auxblob=bytes(map(int,(E/'include/plane_surfaces_aux_payload.inc').read_text().replace('\n','').strip().rstrip(',').split(',')))
physical={502:blob,492:bytes(8192)+auxblob}
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(300):
 g.tick(1,False)
 if g.memory[0xc600]==0x71:break
else:raise AssertionError('boot')
# Use a non-default WRAM page plus sentinel on every SRAM page to detect reader bank/phase damage.
g.memory[0xff70]=5
for page in range(4):g.memory[page,0xa123]=77+page
r=random.Random(216);checked=0;rows=[]
def trigger():
 g.memory[0xc600]=1
 for _ in range(25):
  g.tick(1,False)
  if g.memory[0xc600]==165:break
 else:raise AssertionError(('timeout',checked))
 assert g.memory[0xc640]&7==5,('WRAM bank changed',checked,g.memory[0xc640])
 assert g.memory[0xa123]==80,('SRAM bank changed',checked,g.memory[0xa123])
 assert [g.memory[p,0xa123]for p in range(4)]==[77,78,79,80]
for mission,count in enumerate(counts):
 for ident in range(count):
  bank,ptr=maps[mission];start=ptr-0xc000+15*ident;row=list(physical[bank][start:start+15]);front,back,axis=row[:3]
  for reverse in range(2):
   near,far=(back,front)if reverse else(front,back);descs=row[9:15]if reverse else row[3:9]
   for trial in range(3):
    floors={near:r.randrange(256),far:r.randrange(256)};ceilings={near:r.randrange(256),far:r.randrange(256)}
    for sector in {near,far}:g.memory[5,0xd800+sector]=floors[sector];g.memory[5,0xd900+sector]=ceilings[sector]
    flags=0;resolved=[]
    for k in range(2):
     mat,base,control=descs[3*k:3*k+3];height=floors[far]if control==0 else ceilings[near]if control==1 else ceilings[far];anchor=(base&128)|((base+8*height)&127);resolved.append((mat,anchor))
     if mat!=255:flags|=32 if k==0 else 16
    g.memory[0xc196]=mission;g.memory[0xc601:0xc608]=[ident,near,far,0,trial*5+1,0,0];trigger();got=list(g.memory[0xc620:0xc628]);assert got[0]==(flags| (trial*5+1)) and got[5]==(axis^(2 if reverse else 0)) and got[6]==0 and got[7]==(ident if flags else 255),(mission,ident,reverse,row,got,flags)
    for k,addr in enumerate((0xc630,0xc638)):
     mat,anchor=resolved[k];want=[mat,anchor,0xa4|(axis^(2 if reverse else 0)),255,0]if mat!=255 else[201,37,0xa5,17,0];actual=list(g.memory[addr:addr+5]);assert actual==want,(mission,ident,reverse,k,trial,actual,want,row)
    checked+=1
# Invalid IDs/owners must never fabricate a descriptor from another source row.
for mission,ident,near,far in [(9,0,0,1),(0,255,39,14),(0,85,39,14),(0,0,39,38),(0,0,0,0),(8,255,1,2)]:
 g.memory[0xc196]=mission;g.memory[0xc601:0xc608]=[ident,near,far,0,0,0,0];trigger();assert g.memory[0xc620]==0 and g.memory[0xc627]==255;assert list(g.memory[0xc630:0xc635])==[201,37,0xa5,17,0];checked+=1
# Legacy lower/upper anchors also invalidate the old surface cache key and consume active once.
for flags in (0,64,128,192):
 for lower in (0,1):
  for anchor in (0,48,127,128,184,255):
   g.memory[0xc601:0xc608]=[0,0,1,1,flags,anchor,lower];trigger();valid=bool(flags&(64 if lower else 128));want=[201,anchor if valid else 37,0xa5,255 if valid else 17,0];assert list(g.memory[0xc630:0xc635])==want;assert list(g.memory[0xc638:0xc63d])==want;checked+=1
# Execute the actual fetch_surface cell/orientation cache around source and legacy overrides.
stub=[0x21,0x50,0xc6,0x2a,0xe0,0xb8,0x2a,0xe0,0xb9,0x2a,0xe0,0xba,0x7e,0xe0,0xbb,0x21,0x54,0xc6,0x34,0xc9]
g.memory[5,0xd480:0xd480+len(stub)]=stub
for raw in (0,14,62,109):
 g.memory[0xc650:0xc655]=[raw,5,0x81,37,0];g.memory[0xc604]=2;trigger()
 assert list(g.memory[0xc680:0xc685])==[raw,37,0x81,1,0]
 assert list(g.memory[0xc688:0xc68d])==[88,199,0x83,255,0]
 assert list(g.memory[0xc690:0xc695])==[raw,37,0x81,1,0]
 assert list(g.memory[0xc698:0xc69d])==[raw,184,0x81,255,0]
 assert list(g.memory[0xc6a0:0xc6a5])==[raw,37,0x81,1,0]
 assert g.memory[0xc654]==3
 checked+=1
# Source data bytes occupy the promised upper MBC5 bank without layout translation.
assert rom.read_bytes()[502*16384:502*16384+len(blob)]==blob
assert rom.read_bytes()[492*16384+8192:492*16384+8192+len(auxblob)]==auxblob
# Literal one-shot opaque branch: valid pending, absent pending and unsupported finish.
for flags in (0,1,2,4,7,15,48,255):
 for mat in (0,14,109,254,255):
  for axis in range(4):
   for lower in (0,1):
    g.memory[0xc601:0xc608]=[mat,axis,0,3,flags,184,lower];trigger();valid=bool(flags&4)and mat!=255;want=[mat,184,0xa4|axis,255,0]if valid else[201,37,0xa5,17,0];assert list(g.memory[0xc630:0xc635])==want,(flags,mat,axis,lower,list(g.memory[0xc630:0xc635]),want);assert list(g.memory[0xc638:0xc63d])==want;checked+=1
g.stop(save=False)
report=dict(checked=checked,source_records=sum(counts),opaque_one_shot=320,live_orientation_staging_cases=sum(counts)*6,invalid=6,legacy_one_shot=48,same_cell_cached_reload=4,upper_banks=[502,492],upper_data_sha256=hashlib.sha256(blob).hexdigest(),stage_sha256=hashlib.sha256(stage.encode()).hexdigest(),apply_sha256=hashlib.sha256(apply.encode()).hexdigest(),copy_rom_sha256=hashlib.sha256(copy.encode()).hexdigest(),adapter_rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),checks='Literal production NAKED stage/apply; actual atomic upper-bank copy_rom; 1145 finite sources both orientations and three independent live floor/ceiling sets; absent finishes; invalid mission/source/owner guard; full material/V/authored shade/orientation; paired lower+upper; legacy anchors including zero; one-shot active; FFDB cache invalidation; SRAM3/WRAM5 preservation; literal fetch_surface same-cell descriptor reload after source and legacy overrides; physical bank502 byte identity.')
(out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS',checked,json.dumps(report))
