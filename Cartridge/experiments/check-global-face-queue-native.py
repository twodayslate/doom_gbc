"""Compile literal renderer functions and check native fragment ownership.

Run with the project's GBDK/PyBoy Python environment. This isolated cartridge
uses explicit dither, palette, atlas and publication stubs, so it proves list,
interval, writer-lineage and bitplane ownership contracts; it does not replace
whole-game material, audio, performance or visual acceptance checks.
"""

from pathlib import Path
import argparse,os,subprocess,hashlib,json,random,re,sys
from pyboy import PyBoy
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,default=ROOT/'build/edge-join-audit/global-face-queue-native')
parser.add_argument('--lcc',default=os.environ.get('GBDK_LCC',str(Path.home()/'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc')))
args=parser.parse_args()
E=ROOT/'plugins/phobos/engine';OUT=args.output.resolve();OUT.mkdir(parents=True,exist_ok=True)
DEPTH_BASE=int(re.search(r'^#define DEPTH_TILE_BASE\s+(\d+)',(E/'include/doom.h').read_text(),re.M).group(1))
s=(E/'src/states/flat_geometry.c').read_text();h=(E/'include/flat_faces.h').read_text();p=(E/'src/states/flat_faces.c').read_text();planes=(E/'src/states/planes.c').read_text()
assert 'flat_face_first' in h, 'production globalqueue not on disk yet'
def fun(text,name):
 m=re.search(r'(?:static\s+)?(?:void|uint8_t)\s+'+name+r'\s*\(',text);assert m,name
 a=m.start();q=text.index('{',m.end());depth=1;i=q+1
 while depth:
  if text[i]=='{':depth+=1
  elif text[i]=='}':depth-=1
  i+=1
 return text[a:i]+'\n'
head='''#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#include <string.h>
typedef struct{uint8_t performance_buffer,light;uint16_t depth[40];} FixtureGame;
#define G (*(FixtureGame*)0xc800u)
#define view_mode (*(uint8_t*)0xc100u)
#define HORIZON_Y (*(uint8_t*)0xc0bau)
#define POST_WIDTH (*(uint8_t*)0xd1bcu)
#define PERF_TILES ((uint8_t*)0xd000u)
#define PERF_ATTR ((uint8_t*)0xd200u)
#define DEPTH_TILE_BASE 120
#define FLAT_PIER_MATERIAL 107
#define FLAT_FACE_FIELDS
#define FLAT_FACE_LISTS
#include "flat_faces.h"
void paint_platform_lip(uint16_t span) BANKED;
'''
head=head.replace('#define DEPTH_TILE_BASE 120',f'#define DEPTH_TILE_BASE {DEPTH_BASE}')
geom=s[s.index('void reset_flat_faces'):s.index('/* Convert a packed CGB palette')]
geom+=fun(s,'paint_platform_lip')
(OUT/'geometry.c').write_text('#pragma bank 2\n'+head+geom)
paint=p[p.index('#define DMA_TILE'):]
(OUT/'painter.c').write_text('#pragma bank 3\n'+head+'''#include "flat_face_contrast.h"
#define PLANE_PALETTE_SLOT (*(uint8_t*)0xd217u)
static const uint8_t door_shades[512]={0};
void write_dither_tile(uint8_t*,uint8_t) BANKED;
uint8_t plane_palette_code(uint16_t) BANKED;
'''+paint)
(OUT/'stubs.c').write_text('#pragma bank 4\n'+head+'''#define DMA_TILE ((uint8_t*)0xbf80u)
void write_dither_tile(uint8_t *dst,uint8_t light) BANKED {for(uint8_t y=0;y<8;++y){dst[2*y]=(light&1)?255:0;dst[2*y+1]=(light&2)?255:0;}}
uint8_t plane_palette_code(uint16_t p) BANKED {p;return 0xe4;}
void remap_flat_pixels(uint8_t *p,uint16_t code) BANKED {p;code;}
void adapt_flat_face(void) BANKED {}
void read_flat_background(uint16_t id_attr) BANKED {*(uint16_t*)0xc122=id_attr;++*(uint8_t*)0xc124;for(uint8_t i=0;i<16;++i)DMA_TILE[i]=(uint8_t)(id_attr+i*17u);}
void publish_flat_face(uint16_t cell,uint8_t palette) BANKED {++*(uint8_t*)0xc120;*(uint16_t*)0xc126=cell;((uint16_t*)0xba00u)[*(uint8_t*)0xc120-1]=cell;*(uint8_t*)0xc128=palette;for(uint8_t i=0;i<16;++i)((uint8_t*)0xbc00u)[16u*(*(uint8_t*)0xc120-1)+i]=DMA_TILE[i];PERF_TILES[cell]=200+*(uint8_t*)0xc120;PERF_ATTR[cell]=8|palette;}
''')
stamp=fun(planes,'stamp_projected_edge')
(OUT/'stamp.c').write_text('#pragma bank 5\n'+head+stamp+'''void invoke_stamp(void) BANKED NAKED {__asm
 ld a,(#0xc104)
 ld e,a
 ld a,(#0xc105)
 ld d,a
 ld a,(#0xc106)
 ld c,a
 ld a,(#0xc107)
 ld b,a
 call _stamp_projected_edge
 ret
__endasm;}
''')
(OUT/'main.c').write_text(head+'''void invoke_stamp(void) BANKED;
static uint16_t sp(void) NAKED {__asm ldhl sp,#2
 ld c,l
 ld b,h
 ret
__endasm;}
void main(void){__asm ld sp,#0xcff0 __endasm;DISPLAY_OFF;ENABLE_RAM;SWITCH_RAM(0);SVBK_REG=2;G.performance_buffer=2;*(volatile uint8_t*)0xc110=0x71;while(1)if(*(volatile uint8_t*)0xc110==1){
 *(uint16_t*)0xc118=sp();*(uint8_t*)0xc11c=_current_bank;
 uint8_t c=*(uint8_t*)0xc101;SWITCH_RAM(c==3||c==5?3:0);
 if(c==0)reset_flat_faces();else if(c==1)*(uint8_t*)0xc112=queue_flat_faces(*(uint8_t*)0xc102);else if(c==2)clip_flat_face_span(*(uint16_t*)0xc104);else if(c==3)clip_flat_faces_to_planes(*(uint8_t*)0xc106,*(uint16_t*)0xc104);else if(c==4)paint_platform_lip(*(uint16_t*)0xc104);else if(c==5)paint_flat_faces();else if(c==6)invoke_stamp();
 *(uint8_t*)0xc114=*(uint8_t*)0xa080;*(uint8_t*)0xc11d=_current_bank;*(uint16_t*)0xc11a=sp();*(volatile uint8_t*)0xc110=165;}}
''')
lcc=args.lcc;rom=OUT/'adapter.gbc'
res=subprocess.run([lcc,'-Wl-j','-Wf--std-sdcc11','-Wf--opt-code-speed','-I'+str(E/'include'),'-Wm-yt0x1E','-Wm-yo8','-Wm-ya4','-Wm-yC','-o',str(rom),*[str(OUT/(n+'.c'))for n in ['main','geometry','painter','stamp','stubs']]],capture_output=True,text=True);(OUT/'compile.log').write_text(res.stdout+res.stderr)
if res.returncode:raise RuntimeError(res.stdout+res.stderr)
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for _ in range(300):
 g.tick(1,False)
 if g.memory[0xc110]==0x71:break
else:raise AssertionError('boot')
BASES=(0xd036,0xd0b6,0xd136,0xd236,0xd2b6,0xd336)
def addr(slot,f):return BASES[f]+32*(slot//10)+slot%10
def fields(slot):return [g.memory[addr(slot,f)] for f in range(6)]
def links():return list(g.memory[1,0xa090:0xa0a4]),list(g.memory[1,0xa0a4:0xa0cc]),g.memory[1,0xa0cc]
def call(command,palette=6,span=0,col=0,replacement=0):
 g.memory[0xc101:0xc108]=[command,palette,0,span&255,span>>8,col,replacement]
 g.memory[0xcec0:0xced0]=[0x39]*16
 guard=bytes(g.memory[1,0xa000:0xa090])+bytes(g.memory[1,0xa0d3:0xa140])
 g.memory[0xc110]=1
 for _ in range(500):
  g.tick(1,False)
  if g.memory[0xc110]==165:break
 else:raise AssertionError(('timeout',command))
 assert g.memory[0xc118:0xc11a]==g.memory[0xc11a:0xc11c],('SP',command)
 assert g.memory[0xc11c]==g.memory[0xc11d],('ROMbank',command)
 assert list(g.memory[0xcec0:0xced0])==[0x39]*16,('stackcanary',command)
 assert bytes(g.memory[1,0xa000:0xa090])+bytes(g.memory[1,0xa0d3:0xa140])==guard,('checkpoint-fuses-epoch-canary',command)
 assert g.memory[0xc114]==(0x93 if command in(3,5)else 0x90),('SRAMreturn',command,g.memory[0xc114])
 return g.memory[0xc112]
def fixture():
 g.memory[0xff70]=2
 for bank in(0,1,3):
  g.memory[bank,0xa000:0xc000]=[(i*13+7)&255 for i in range(8192)]
 g.memory[0,0xa080]=0x90;g.memory[3,0xa080]=0x93
 g.memory[0xd000:0xd400]=[(i*19+11)&255 for i in range(1024)]
 g.memory[0xd217]=255;g.memory[0xc800]=2;g.memory[0xc801]=0;g.memory[0xc802:0xc852]=[v for _ in range(40)for v in(252,3)]
 g.memory[3,0xaac0:0xab10]=[0]*80;g.memory[0xce05]=0;g.memory[0xc0ba]=56;g.memory[0xc100]=1;g.memory[0xc120:0xc130]=[0]*16
 call(0)
def offer(col,top,bottom,depth=40,width=1,light=9,mode=1,palette=6,rows=0,visit=True,lower=1):
 g.memory[0xd1bc]=width;g.memory[0xd5a6:0xd5a8]=[top,bottom];g.memory[0xffa8]=col;g.memory[0xce03]=depth;g.memory[0xd5aa]=9-light;g.memory[0xffba]=0;g.memory[0xffb4]=0;g.memory[0xffbb]=0;g.memory[0xffd5]=1;g.memory[0xd216]=1;g.memory[0xffdd]=75;g.memory[0xffd1]=rows;g.memory[0xffc7]=0;g.memory[0xc100]=mode
 g.memory[0xffd5]=lower;g.memory[0xd216]=lower
 if visit:call(2,span=top|(bottom<<8))
 return call(1,palette=palette)
def invariant(expected_count=None):
 heads,nxt,rawcount=links();count=rawcount&63;assert count<=40
 if expected_count is not None:assert count==expected_count,(count,expected_count)
 seen=[];cols={}
 for col,first in enumerate(heads):
  chain=[];at=first
  while at!=255:
   assert at<count and at not in seen,('badlist',col,at,count,chain)
   seen.append(at);chain.append(at);at=nxt[at]
  cols[col]=chain
 assert sorted(seen)==list(range(count)),('orphan',seen,count)
 return cols
checks=[]
def seed(records,current=None):
 fixture();heads=[255]*20;nxt=[255]*40;tails={}
 for slot,q in enumerate(records):
  col,row,lo,hi,light,dep,old,attr,flags,left,right=q
  vals=[row|flags,lo+8*(hi-1),light*8+(attr&7),old,attr,dep]
  for f,v in enumerate(vals):g.memory[addr(slot,f)]=v
  g.memory[3,0xaac0+2*slot:0xaac2+2*slot]=[left,right]
  if col in tails:nxt[tails[col]]=slot
  else:heads[col]=slot
  tails[col]=slot
 g.memory[1,0xa090:0xa0a4]=heads;g.memory[1,0xa0a4:0xa0cc]=nxt;g.memory[1,0xa0cc]=len(records);g.memory[1,0xa0cd]=2
 g.memory[0xd136]|=128
 for col,row,lo,hi,light,dep,old,attr,flags,left,right in records:
  cell=row*32+col;g.memory[0xd000+cell]=old;g.memory[0xd200+cell]=attr
 if current:
  for col,row,tile,attr in current:g.memory[0xd000+row*32+col]=tile;g.memory[0xd200+row*32+col]=attr
 invariant(len(records))
def bg(old):return [(old+i*17)&255 for i in range(16)]
def compose(old,recs):
 pixel=bg(old)
 for q in recs:
  col,row,lo,hi,light,dep,_,attr,flags,left,right=q
  masks=[(y,(0 if left>>y&1 else 240)|(0 if right>>y&1 else 15))for y in range(lo,hi)]
  for attempt in range(2):
   a=255 if light&1 else 0;b=255 if light&2 else 0
   if attempt or any(((a^pixel[2*y])|(b^pixel[2*y+1]))&mask for y,mask in masks):break
   light=light-2 if light>=2 else light+2
  if not any(((a^pixel[2*y])|(b^pixel[2*y+1]))&mask for y,mask in masks):continue
  for y,mask in masks:
   pixel[2*y]=(pixel[2*y]&~mask)|(a&mask);pixel[2*y+1]=(pixel[2*y+1]&~mask)|(b&mask)
 return pixel
cases=[];failures=[]
def test(name,fn):
 try:fn();cases.append(name)
 except AssertionError as e:failures.append(dict(name=name,error=repr(e)));print('FAIL',name,repr(e),flush=True)
# Append-only, exact duplicates, overlap conflicts and no list corruption.
def duplicates():
 fixture()
 for i,(lo,hi)in enumerate([(1,2),(3,4),(5,6)]):offer(7,80+lo,80+hi,depth=60-i*5);invariant(i+1)
 before=[fields(i)for i in range(3)];offer(7,85,86,depth=50);invariant(3);assert [fields(i)for i in range(3)]==before
 offer(7,82,84,depth=50);invariant(3);assert fields(1)[0]&32 and not fields(0)[0]&32 and not fields(2)[0]&32
 testcount=3
for width in(1,2,4):
 def wide(width=width):
  fixture();offer(6,81,82,width=width);cols=invariant(width);assert all(len(cols[c])==int(6<=c<6+width)for c in range(20))
  fixture();offer(19,81,82,width=width);cols=invariant(1);assert cols[19]==[0]
 test('queue-width'+str(width),wide)
test('exact-duplicate-and-overlap',duplicates)
# A tall room wall must preserve real ceiling/floor pixels in BOTH boundary
# cells. A correct wall-ink termination with the wrong outside color is a
# visible geometry defect even when its projected coordinates are exact.
for mode in (1,3):
 for width in (1,2,4):
  def room_boundaries(mode=mode,width=width):
   fixture()
   for col in range(5,5+width):
    for row in (2,12):
     cell=row*32+col;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=5
   g.memory[0xffd2]=2
   offer(5,19,101,width=width,light=1,mode=mode,palette=1,rows=11,lower=0)
   columns=invariant(2*width)
   for col in range(5,5+width):
    slots=columns[col]
    assert [fields(i)[0]&15 for i in slots]==[2,12]
    assert [fields(i)[1]&63 for i in slots]==[3+8*7,8*4]
    assert all(fields(i)[3:5]==[17,5] for i in slots)
   call(5)
   assert g.memory[0xc120]==2*width
   for i in range(2*width):
    data=list(g.memory[3,0xbc00+16*i:0xbc10+16*i])
    lo,hi=(3,8) if i%2==0 else (0,5)
    expected=bg(17)
    assert all(data[2*y:2*y+2]==expected[2*y:2*y+2]
               for y in range(8) if not lo<=y<hi),('room outside pixels',mode,width,i)
  test('room-ceiling-and-floor-mode'+str(mode)+'-width'+str(width),room_boundaries)
# Every third+ fragment must participate in nearer wall clipping and floor clipping.
for width in(1,2,4):
 def clips(width=width):
  recs=[]
  for col in range(5,5+width):
   for lo,hi in[(1,2),(3,4),(5,7)]:recs.append((col,10,lo,hi,9,60,17,6,0,0,0))
  seed(recs);g.memory[0xd1bc]=width;g.memory[0xffa8]=5;g.memory[0xce03]=20;call(2,span=86|(87<<8))
  for i,q in enumerate(recs):
   if q[2]==5:assert fields(i)[1]==5+8*5 and fields(i)[0]&16
   else:assert not fields(i)[0]&16
  seed(recs);g.memory[3,0xae80:0xaea0]=[0]*32;g.memory[3,0xaec0:0xaed0]=[0]*16;g.memory[3,0xafc8:0xafcc]=[0]*4
  for half in(0,1):g.memory[3,0xae80+3+half*8]=255;g.memory[3,0xaec0+3+half*8]=255
  call(3,span=0,col=5)
  for i,q in enumerate(recs):
   want=sum(1<<y for y in range(q[2],q[3]))if q[0]==5 else 0
   assert list(g.memory[3,0xaac0+2*i:0xaac2+2*i])==[want,want],(i,q,want,list(g.memory[3,0xaac0+2*i:0xaac2+2*i]))
 test('clip-wall-and-floor-width'+str(width),clips)
# Lip suppression must find the third entry, preserving ordinary fallback otherwise.
for width in(1,2,4):
 def lips(width=width):
  recs=[]
  for col in range(7,7+width):
   recs.extend([(col,2,1,2,9,40,17,6,0,0,0),(col,5,1,2,9,40,17,6,0,0,0),(col,10,3,8,9,40,17,6,0,0,0)])
  seed(recs);g.memory[0xd1bc]=width;g.memory[0xffa8]=7;g.memory[0xce03]=40;g.memory[0xff9d]=0;g.memory[0xff9e]=112
  cell=10*32+7;before=list(g.memory[0xd000:0xd400]);call(4,span=83|(110<<8));assert list(g.memory[0xd000:0xd400])==before
 test('lip-third-entry-width'+str(width),lips)
# Grouped publication must preserve every independent fragment and untouched row/half.
for count in(1,2,3,4,8):
 for currentflag in(0,16):
  def painter(count=count,currentflag=currentflag):
   recs=[(7,10,y,y+1,1+(y%3),90-y,17 if not currentflag or y==0 else 29,6,currentflag if y==count-1 else 0,1<<y if y%2 else 0,1<<y if y%3==0 else 0)for y in range(count)]
   currenttile=43 if currentflag else 17;seed(recs,[(7,10,currenttile,6)])
   # Common oldest lineage is deliberately supplied by the farthest entry.
   base=currenttile if currentflag else 17;expected=compose(base,recs);call(5)
   assert g.memory[0xc120]==1 and g.memory[0xc124]==1,('publish/read count',g.memory[0xc120],g.memory[0xc124])
   got=list(g.memory[3,0xbc00:0xbc10]);assert got==expected,(count,currentflag,got,expected)
   assert all(fields(i)[0]&64 for i in range(count))
  test('painter-fragments'+str(count)+'-current'+str(currentflag),painter)
# Full forty, no evictions or danglinglinks, coarse fallback then preserve prior same-cell fragments.
def capacity():
 fixture()
 for col in range(20):offer(col,81,82,depth=50,light=9);offer(col,89,90,depth=50,light=9)
 invariant(40);before=[fields(i)for i in range(40)];ret=offer(7,85,86,depth=40,light=8);invariant(40)
 assert links()[2]&128 and ret>0 and g.memory[0xffd2]==10
 assert all(fields(i)[1:]==before[i][1:]for i in range(40)),('recordevicted')
 # Simulate actual caller's ordinary coarsefallback for this full-rowfill.
 cell=10*32+7;g.memory[0xd000+cell]=128;g.memory[0xd200+cell]=6
 call(5)
 # At least the previouslyaccepted span in this cell must remain owned.
 assert fields(14)[0]&16,('capacity-writer did not carry accepted samecell BG ownership')
 testcount=40
test('full40-and41st-safe-fallback',capacity)
# Equal-depth offer order carries the originalBG through each recognizedownfill.
def equal_depth_lineage():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6;recs=[]
 for lo,hi,light in[(1,2,1),(3,4,2),(5,6,3)]:
  offer(7,80+lo,80+hi,depth=50,light=light)
  recs.append((7,10,lo,hi,light,50,17,6,0,0,0))
  assert fields(len(recs)-1)[3:5]==[17,6],fields(len(recs)-1)
  g.memory[0xd000+cell]=DEPTH_BASE+light;g.memory[0xd200+cell]=6
 invariant(3);call(5);assert g.memory[0xc120]==1
 assert list(g.memory[3,0xbc00:0xbc10])==compose(17,recs)
test('equal-depth-oldest-bg-through-own-fill',equal_depth_lineage)
def foreign_lineage():
 recs=[(7,10,1,2,1,60,17,6,0,0,0),(7,10,3,4,2,60,29,6,0,0,0),(7,10,5,6,3,60,17,6,0,0,0)]
 seed(recs,[(7,10,17,6)]);call(5);assert g.memory[0xc120]==0,('unprovenBGlineagepublished')
test('foreign-bg-lineage-conservative-refusal',foreign_lineage)
# Actual native late stamp: all linked fragments, correcttile lineage, allwidths.
for width in(0,1,2,4):
 for owner in(2,3):
  def stamps(width=width,owner=owner):
   records=[]
   for i in range(40):
    col=6+i%4;row=10 if i%3 else 2
    flags=(0,16,32,64,128)[i%5]
    old=17 if i%7 else 18;attr=6 if i%11 else 7
    records.append((col,row,i%7,min(8,i%7+1),1,50,old,attr,flags,0,0))
   seed(records)
   # The actualvisible predecessor is fixed, independentlyof records.
   for col in range(6,10):g.memory[0xd000+10*32+col]=17;g.memory[0xd200+10*32+col]=6
   g.memory[1,0xa0cd]=owner;g.memory[0xd1bc]=width
   before=list(g.memory[0xd000:0xd400]);want=before.copy();replacement=0x0b99;cell=10*32+6
   if owner==2:
    for slot,q in enumerate(records):
     col,row,lo,hi,light,dep,old,attr,flags,left,right=q
     if 6<=col<min(20,6+width) and row==10 and not flags&112 and old==17 and attr==6:
      want[addr(slot,3)-0xd000]=replacement&255;want[addr(slot,4)-0xd000]=replacement>>8
   want[cell]=replacement&255;want[cell+512]=replacement>>8
   call(6,span=0xd000+cell,col=replacement&255,replacement=replacement>>8)
   assert list(g.memory[0xd000:0xd400])==want,('stamp',width,owner,[(i,x,y)for i,(x,y)in enumerate(zip(g.memory[0xd000:0xd400],want))if x!=y][:12])
  test('global-stamp-width'+str(width)+'-owner'+str(owner),stamps)
# Independentintervaloracle againstliteralnativeclip, includingfull40lists.
R=random.Random(2803)
for ci in range(220):
 def randomclip(ci=ci):
  count=R.randrange(1,41);recs=[]
  for i in range(count):
   lo=R.randrange(8);hi=R.randrange(lo+1,9);recs.append((R.randrange(20),R.randrange(14),lo,hi,R.randrange(1,4),R.randrange(1,256),17,6,R.choice([0,0,16,32,128]),0,0))
  seed(recs);col=R.randrange(20);width=R.choice([0,1,2,4]);top=R.randrange(112);bottom=R.randrange(top+1,113);depth=R.randrange(256)
  want=[fields(i)for i in range(count)];g.memory[0xd1bc]=width;g.memory[0xffa8]=col;g.memory[0xce03]=depth
  for i,q in enumerate(recs):
   x,row,lo,hi,light,dep,old,attr,flags,left,right=q
   alo=row*8+lo;ahi=row*8+hi
   if not(col<=x<min(20,col+width))or flags&32 or depth>=dep or top>=ahi or bottom<=alo:continue
   if(top<=alo and bottom>=ahi)or(top>alo and bottom<ahi):want[i][0]|=32
   else:
    if top<=alo:alo=bottom
    else:ahi=top
    want[i][0]|=16;want[i][1]=(alo&7)+8*((ahi-1)&7)
  call(2,span=top|(bottom<<8));assert [fields(i)for i in range(count)]==want,('randomclip',ci,col,width,top,bottom,depth)
  invariant(count)
 test('interval-oracle-'+str(ci),randomclip)
# Thecoarse-shader fingerprint is intentionally NOT ownershipauthority.
# Preserve thiscase as an explicitcapacity limitation,not a hiddenPASS.
def capacity_shader_limit():
 fixture()
 for col in range(20):offer(col,81,82,depth=50,light=1);offer(col,89,90,depth=50,light=1)
 cell=10*32+7;g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6
 offer(7,85,86,depth=40,light=2);invariant(40)
 before=fields(14);g.memory[0xd000+cell]=DEPTH_BASE+2;g.memory[0xd200+cell]=6;call(5)
 count=g.memory[0xc120];published=[g.memory[3,0xba00+2*i]+256*g.memory[3,0xba01+2*i]for i in range(count)]
 return dict(record=before,current_bg_flag=bool(before[0]&16),actual_published_cells=published,published_cell_preserved=cell in published,policy='Strictsaved-fingerprintcapacitygrant declines ownshader-onlycurrent-own-shader; after-different-fallback earlierrefinement is unprovable. Coarseresult remains. No unsafeownershipgrant made.')
capacity_limit=capacity_shader_limit()

# Foreignwall has the samecoarsetile class as A, butactualnativeclip must
# retain C outside allsurvivingfragment spans rather than restoring F.
def foreign_same_shader_clipped():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6
 offer(7,81,87,depth=60,light=1)
 g.memory[0xffa8]=7;g.memory[0xd1bc]=1;g.memory[0xce03]=30;call(2,span=81|(84<<8))
 assert fields(0)[0]&16 and fields(0)[1]==4+8*6
 g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6
 offer(7,80,81,depth=20,light=2);invariant(2)
 assert fields(1)[0]&16
 recs=[(7,10,4,7,1,60,17,6,16,0,0),(7,10,0,1,2,20,17,6,16,0,0)]
 call(5);assert g.memory[0xc120]==1
 assert list(g.memory[3,0xbc00:0xbc10])==compose(DEPTH_BASE+1,recs),('foreignsamecolorC overwrittenwitholdF')
test('foreign-same-shader-C-with-nativeclip',foreign_same_shader_clipped)
# Independentper-plane numericoracle applied to ALL entries, not 2percolumn.
for ci in range(320):
 def randomfloor(ci=ci):
  count=R.randrange(3,41);recs=[]
  target=R.randrange(20)
  for i in range(count):
   lo=R.randrange(8);hi=R.randrange(lo+1,9);recs.append((target if i%3 else R.randrange(20),R.randrange(14),lo,hi,R.randrange(1,4),R.randrange(256),17,6,R.choice([0,0,0,16,32,64,128]),R.randrange(256),R.randrange(256)))
  seed(recs);high=R.randrange(65536);low=R.randrange(0,200000);valid=[R.randrange(256)for _ in range(16)];dry=[R.randrange(256)for _ in range(16)];riser=[R.randrange(256)for _ in range(16)]
  g.memory[3,0xaec0:0xaed0]=valid;g.memory[3,0xae80:0xae90]=dry;g.memory[3,0xae90:0xaea0]=riser;g.memory[3,0xafc8:0xafcc]=list(low.to_bytes(4,'little'))
  want=[fields(i)for i in range(count)];masks=[]
  for i,q in enumerate(recs):
   x,row,lo,hi,light,bin,old,attr,flags,left,right=q;mm=[left,right];dep=4*max(0,bin-1-bin*bin//8192)
   # Current-background ownership is independent of nearer-floor masking:
   # every pixel outside this face must have been successfully written in
   # BOTH halves, and an excluded riser is not a horizontal write.
   if x==target and not flags&96 and 7<=row<14 and all(
       all(lo<=y<hi or (valid[row-7+half*8]>>y)&1 and not (riser[row-7+half*8]>>y)&1
           for y in range(8)) for half in (0,1)):
    want[i][0]|=16
   if x==target and not flags&96 and 7<=row<14 and dep:
    for y in range(lo,hi):
     sample=(row*8+y-56)*dep;bit=1<<y
     for half in(0,1):
      at=row-7+half*8
      if valid[at]&bit and not riser[at]&bit and (sample>high if dry[at]&bit else low<65536 and sample>low):mm[half]|=bit;want[i][0]|=16
   masks+=mm
  call(3,span=high,col=target)
  assert [fields(i)for i in range(count)]==want,('floorrecords',ci)
  got=list(g.memory[3,0xaac0:0xaac0+2*count]);assert got==masks,('floormasks',ci,got,masks)
  invariant(count)
 test('floor-numeric-all-list-'+str(ci),randomfloor)

def foreign_same_shader_disjoint():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6
 offer(7,81,82,depth=60,light=1)
 # ForeignC is not itself deferred. Requirednativeclip sees nooverlapwithA.
 g.memory[0xffa8]=7;g.memory[0xd1bc]=1;g.memory[0xce03]=30;call(2,span=84|(85<<8))
 assert not fields(0)[0]&16
 g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6
 offer(7,87,88,depth=20,light=2);invariant(2)
 captured=[fields(0),fields(1)];assert captured[0][0]&32 and not captured[1][0]&32
 recs=[(7,10,7,8,2,20,DEPTH_BASE+1,6,0,0,0)]
 call(5);got=list(g.memory[3,0xbc00:0xbc10]);want=compose(DEPTH_BASE+1,recs)
 assert got==want,('foreign-disjoint-C-lost',captured,got,want)
test('foreign-same-shader-disjoint-C-with-nativeclip',foreign_same_shader_disjoint)

# Explicitwriterlifecycle: successfulownshortqueues, finalunmatchedwriter,
# reset/page/probe barriers, and preciseackdepthmismatch.
def protocol_ack_no_next():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6;recs=[]
 for lo,hi,light in[(1,2,1),(3,4,2),(5,6,3)]:
  offer(7,80+lo,80+hi,depth=50,light=light)
  assert g.memory[1,0xa0ce]==255,('shortwriter notacknowledged')
  recs.append((7,10,lo,hi,light,50,17,6,0,0,0));g.memory[0xd000+cell]=DEPTH_BASE+light;g.memory[0xd200+cell]=6
 call(5);assert g.memory[0xc120]==1
 assert list(g.memory[3,0xbc00:0xbc10])==compose(17,recs)
 assert g.memory[1,0xa0ce]==255
test('writer-acknowledged-threechain-no-nextwriter',protocol_ack_no_next)
def protocol_final_foreign_flush():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6;offer(7,81,82,depth=60,light=1)
 g.memory[0xffa8]=7;g.memory[0xd1bc]=1;g.memory[0xce03]=30;call(2,span=84|(85<<8));assert g.memory[1,0xa0ce]==84
 g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6;call(5)
 assert g.memory[1,0xa0ce]==255 and fields(0)[0]&32
 assert g.memory[0xc120]==0 and g.memory[0xd000+cell]==DEPTH_BASE+1,('foreignfinalwriter erased')
test('writer-final-foreign-flushed-by-compositor',protocol_final_foreign_flush)
def protocol_reset():
 fixture();offer(7,81,82);g.memory[0xffa8]=7;g.memory[0xce03]=10;call(2,span=84|(85<<8));assert g.memory[1,0xa0ce]==84
 call(0);invariant(0);assert g.memory[1,0xa0ce]==255 and g.memory[0xd136]&128==0
 testcount=0
test('writer-reset-clears-lifecycle-and-heads',protocol_reset)
def protocol_page_mismatch():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6
 offer(7,81,82,depth=60,light=1);g.memory[0xffa8]=7;g.memory[0xce03]=30;call(2,span=84|(85<<8))
 g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6
 pending=list(g.memory[1,0xa0ce:0xa0d3])
 g.memory[0xff70]=3;g.memory[0xc800]=3;g.memory[0xd000:0xd400]=[77]*1024;g.memory[0xd136]=128
 before=list(g.memory[0xd000:0xd400]);call(5)
 # A wrong-page consumer cannot read records OR steal the real page's
 # unregistered writer, which must still invalidate restoration on return.
 want=before.copy();want[0x136]&=127
 assert list(g.memory[0xd000:0xd400])==want and g.memory[0xc120]==0
 assert list(g.memory[1,0xa0ce:0xa0d3])==pending
 g.memory[0xff70]=2;g.memory[0xc800]=2;call(5)
 assert g.memory[1,0xa0ce]==255 and fields(0)[0]&32
 assert g.memory[0xc120]==0 and g.memory[0xd000+cell]==DEPTH_BASE+1
test('writer-page-mismatch-no-crosspage-recordwrites',protocol_page_mismatch)
def protocol_depth_mismatch():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6;offer(7,81,82,depth=60,light=1)
 g.memory[0xffa8]=7;g.memory[0xce03]=30;call(2,span=84|(85<<8));g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6
 offer(7,84,85,depth=20,light=2,visit=False)
 assert fields(0)[0]&32 and g.memory[1,0xa0ce]==255
test('writer-depth-mismatch-is-not-acknowledgement',protocol_depth_mismatch)
def protocol_probe():
 fixture();offer(7,81,82);g.memory[0xffa8]=7;g.memory[0xce03]=20;call(2,span=84|(85<<8));pending=list(g.memory[1,0xa0ce:0xa0d3]);rows=[fields(0)];meta=links()
 g.memory[0xce05]=1;call(2,span=88|(89<<8));assert list(g.memory[1,0xa0ce:0xa0d3])==pending and fields(0)==rows[0]and links()==meta
 g.memory[0xce05]=0
test('probe-span-does-not-steal-main-writer',protocol_probe)

print('contracts',len(cases),'failures',len(failures),flush=True)
report=dict(status='FAIL'if failures else'PASS',checked=len(cases)+len(failures),passed=len(cases),failed=len(failures),checks=cases,failures=failures,source_sha256=hashlib.sha256(s.encode()).hexdigest(),header_sha256=hashlib.sha256(h.encode()).hexdigest(),painter_sha256=hashlib.sha256(p.encode()).hexdigest(),planes_sha256=hashlib.sha256(planes.encode()).hexdigest(),stamp_sha256=hashlib.sha256(stamp.encode()).hexdigest(),script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),capacity_shader_fallback_limitation=capacity_limit,production_depth_tile_base=DEPTH_BASE,metadata=dict(bank=1,start='A090',end_exclusive='A0D3',heads=20,links=40,allocated_count='A0CC',ownerpage='A0CD',writer='A0CE..A0D2'),oracle_scope=['exactnative linked inventory/interval/pixelownership','67Bmetadata only; checkpoint/fuses and rayepoch canaries','scalar and mask arithmetic independentPython','samecell globalgrouping and strictbackgroundlineage','real clip-to-queue writerack/lifecycle'],scope='Literal productionqueue/reset/wallclip/floorclip/lip/stamp/painter in isolatednativeROM. Dither/remap/adaptivecontrast/atlas/publication are explicit deterministic stubs to test fragmentownership,not palette/readability. IndependentPython list/row/bitplane oracle. No fullgame/PCM/FPS claim.')
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n')
assert not failures,failures

g.stop(save=False)
