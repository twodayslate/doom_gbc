"""Check native coarse-backed capacity reuse and fine-background ownership.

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
geom+='uint8_t invoke_reserve(uint16_t arg) BANKED { return reserve_flat_face((uint8_t)arg,arg>>8,*(uint8_t*)0xc108u); }\n'
geom+=(ROOT/'experiments/fixtures/flat-floor-clip-v28.inc').read_text().replace('clip_flat_faces_to_planes','legacy_floor_clip')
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
uint8_t invoke_reserve(uint16_t) BANKED;
void legacy_floor_clip(uint8_t,uint16_t) BANKED;
static uint16_t sp(void) NAKED {__asm ldhl sp,#2
 ld c,l
 ld b,h
 ret
__endasm;}
void main(void){__asm ld sp,#0xcff0 __endasm;DISPLAY_OFF;ENABLE_RAM;SWITCH_RAM(0);SVBK_REG=2;G.performance_buffer=2;*(volatile uint8_t*)0xc110=0x71;while(1)if(*(volatile uint8_t*)0xc110==1){
 *(uint16_t*)0xc118=sp();*(uint8_t*)0xc11c=_current_bank;
 uint8_t c=*(uint8_t*)0xc101;SWITCH_RAM(c==3||c==5||c==8?3:0);
 if(c==0)reset_flat_faces();else if(c==1)*(uint8_t*)0xc112=queue_flat_faces(*(uint8_t*)0xc102);else if(c==2)clip_flat_face_span(*(uint16_t*)0xc104);else if(c==3)clip_flat_faces_to_planes(*(uint8_t*)0xc106,*(uint16_t*)0xc104);else if(c==4)paint_platform_lip(*(uint16_t*)0xc104);else if(c==5)paint_flat_faces();else if(c==6)invoke_stamp();else if(c==7)*(uint8_t*)0xc112=invoke_reserve(*(uint16_t*)0xc104);else if(c==8)legacy_floor_clip(*(uint8_t*)0xc106,*(uint16_t*)0xc104);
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
 assert g.memory[0xc114]==(0x93 if command in(3,5,8)else 0x90),('SRAMreturn',command,g.memory[0xc114])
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
def offer(col,top,bottom,depth=40,width=1,light=9,mode=1,palette=6,rows=0,visit=True):
 g.memory[0xd1bc]=width;g.memory[0xd5a6:0xd5a8]=[top,bottom];g.memory[0xffa8]=col;g.memory[0xce03]=depth;g.memory[0xd5aa]=9-light;g.memory[0xffba]=0;g.memory[0xffb4]=0;g.memory[0xffbb]=0;g.memory[0xffd5]=1;g.memory[0xd216]=1;g.memory[0xffdd]=75;g.memory[0xffd1]=rows;g.memory[0xffc7]=0;g.memory[0xc100]=mode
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

def seed(records,current=None):
 fixture();heads=[255]*20;nxt=[255]*40;tails={}
 for slot,q in enumerate(records):
  col,row,lo,hi,light,dep,old,attr,flags,left,right=q[:11]
  vals=[row|flags,(lo+8*(hi-1))|(64 if len(q)>11 and q[11] else 0),light*8+(attr&7),old,attr,dep]
  for f,v in enumerate(vals):g.memory[addr(slot,f)]=v
  g.memory[3,0xaac0+2*slot:0xaac2+2*slot]=[left,right]
  if col in tails:nxt[tails[col]]=slot
  else:heads[col]=slot
  tails[col]=slot
 g.memory[1,0xa090:0xa0a4]=heads;g.memory[1,0xa0a4:0xa0cc]=nxt;g.memory[1,0xa0cc]=len(records);g.memory[1,0xa0cd]=2
 g.memory[0xd136]|=128
 for q in records:
  col,row,lo,hi,light,dep,old,attr,flags,left,right=q[:11]
  cell=row*32+col;g.memory[0xd000+cell]=old;g.memory[0xd200+cell]=attr
 if current:
  for col,row,tile,attr in current:g.memory[0xd000+row*32+col]=tile;g.memory[0xd200+row*32+col]=attr
 invariant(len(records))

def bg(old):return [(old+i*17)&255 for i in range(16)]

def compose(old,recs):
 pixel=bg(old)
 for q in recs:
  col,row,lo,hi,light,dep,_,attr,flags,left,right=q[:11]
  masks=[(y,(0 if left>>y&1 else 240)|(0 if right>>y&1 else 15))for y in range(lo,hi)]
  for attempt in range(2):
   a=255 if light&1 else 0;b=255 if light&2 else 0
   if attempt or any(((a^pixel[2*y])|(b^pixel[2*y+1]))&mask for y,mask in masks):break
   light=light-2 if light>=2 else light+2
  if not any(((a^pixel[2*y])|(b^pixel[2*y+1]))&mask for y,mask in masks):continue
  for y,mask in masks:
   pixel[2*y]=(pixel[2*y]&~mask)|(a&mask);pixel[2*y+1]=(pixel[2*y+1]&~mask)|(b&mask)
 return pixel

checks=[];failures=[]
def test(name,fn):
 try:fn();checks.append(name)
 except AssertionError as err:failures.append(dict(name=name,error=repr(err)));print('FAIL',name,repr(err),flush=True)

def actual():
 cols=invariant();owner={slot:col for col,chain in cols.items()for slot in chain};return [(owner[i],fields(i))for i in range(links()[2]&63)]
def rec(col,row=4,lo=1,hi=2,light=1,dep=60,old=17,attr=6,flags=0,cert=True):return(col,row,lo,hi,light,dep,old,attr,flags,0,0,cert)
def pool():
 # Eight in donor0 and two each in1..16, leaving17..19 unrepresented.
 return [rec(0,row=1+i//4,lo=1+2*(i%4),hi=2+2*(i%4),dep=100+i)for i in range(8)]+[rec(c,row=3+i,dep=20+2*c+i)for c in range(1,17)for i in range(2)]
def coarse(records,except_indices=()):
 return [(q[0],q[1],DEPTH_BASE+q[4],q[7]&7)for i,q in enumerate(records)if i not in except_indices]
def model(records,receiver,depth,current,mode=1,receiving_override=None):
 # Python oracle selects visible coarse-backed victims using the declared policy.
 alive=[i for i,q in enumerate(records)if not(q[8]&96)];dead=set(range(len(records)))-set(alive)
 if not mode&1:return records,None,False
 if dead:return [records[i]for i in alive],None,True
 counts={c:sum(records[i][0]==c for i in alive)for c in range(20)};receiving=counts[receiver] if receiving_override is None else receiving_override;eligible=[]
 for i in alive:
  q=records[i];c,row,lo,hi,light,dep,old,attr,flags,_,_=q[:11]
  if receiving<2:
   if counts[c]<=2:continue
  elif c!=receiver or depth>=dep:continue
  if len(q)<=11 or not q[11]:continue
  if current.get((c,row))!=(DEPTH_BASE+light,attr&7):continue
  if any(r[0]==c and r[1]==row and not(r[8]&112) and(r[6],r[7])!=(old,attr)for r in records):continue
  eligible.append(i)
 if not eligible:return records,None,False
 # Unique depth fixtures; ties use existing per-column allocation order.
 best=max(records[i][5]for i in eligible);victim=max(i for i in eligible if records[i][5]==best)
 q=records[victim];out=[]
 for i,r in enumerate(records):
  if i==victim:continue
  if r[:2]==q[:2]:r=(*r[:8],r[8]|16,*r[9:])
  out.append(r)
 return out,victim,True

def reserve_check(records,receiver=19,depth=10,mode=1,current=None,overflow=0,pending=(255,92,3,4,50),pending_active=True,receiving_override=None):
 cur=coarse(records)if current is None else current
 seed(records,current=cur);g.memory[0xc100]=mode;g.memory[1,0xa0cc]=len(records)|overflow;g.memory[1,0xa0ce:0xa0d3]=pending
 receiving=sum(q[0]==receiver and not(q[8]&96)for q in records)if receiving_override is None else receiving_override
 g.memory[0xc108]=receiving
 if not pending_active:g.memory[0xd136]&=127
 expected,victim,ok=model(records,receiver,depth,{(c,r):(t,a)for c,r,t,a in cur},mode,receiving)
 before_sram=[bytes(g.memory[bank,0xa000:0xbfff])+bytes([g.memory[bank,0xbfff]])if bank!=1 else bytes(g.memory[1,0xa000:0xa090])+bytes(g.memory[1,0xa0d3:0xbfff])+bytes([g.memory[1,0xbfff]])for bank in range(4)]
 beforegrid=_visible();beforemasks=bytes(g.memory[3,0xaac0:0xab10]);result=call(7,span=receiver|(depth<<8));observed=actual()
 assert bool(result)==ok,('return',result,ok)
 after_sram=[bytes(g.memory[bank,0xa000:0xbfff])+bytes([g.memory[bank,0xbfff]])if bank!=1 else bytes(g.memory[1,0xa000:0xa090])+bytes(g.memory[1,0xa0d3:0xbfff])+bytes([g.memory[1,0xbfff]])for bank in range(4)]
 assert before_sram==after_sram,'write outside67Bmetadata arena'
 expected_fields=[]
 for n,q in enumerate(expected):
  c,r,lo,hi,light,dep,old,attr,flags,_,_=q[:11]
  expected_fields.append((c,[r|flags,(lo|((hi-1)<<3))|(64 if len(q)>11 and q[11] else 0),light*8+(attr&7)|(128 if n==0 and pending_active else 0),old,attr,dep]))
 assert observed==expected_fields,('records',observed,expected_fields)
 assert g.memory[1,0xa0cd]==2,'ownerchanged'
 assert tuple(g.memory[1,0xa0ce:0xa0d3])==pending,('writer changed',list(g.memory[1,0xa0ce:0xa0d3]))
 assert _visible()==beforegrid,'coarsepixelschanged'
 assert bytes(g.memory[3,0xaac0:0xab10])==beforemasks,'premature masks changed'
 assert (links()[2]&128)==(overflow|(128 if victim is not None else 0)),'overflow event flag wrong'
 if ok:
  assert all(fields(i)[0]==255 for i in range(len(expected),40)), 'trailingrowsnotcleared'
 return victim,observed
# Replace hidden-map-inclusive snapshot with visible hardware cells only.
_visible=lambda:bytes(v for base in(0xd000,0xd200)for y in range(14)for v in g.memory[base+32*y:base+32*y+20])
# The generated reserve_check uses this textual replacement in the runner source below.
def donation():
 r=pool();v,a=reserve_check(r);assert v==7;assert sum(c==0 for c,f in a)==7

def no_coarse():
 r=pool();v,a=reserve_check(r,current=[]);assert v is None and len(a)==40

def donor_two():
 r=pool();cur=[q for q in coarse(r)if q[0]!=0];v,a=reserve_check(r,current=cur);assert v is None and len(a)==40

def textured():reserve_check(pool(),mode=0)
def slot_zero():
 r=pool();q=r[0];r[0]=(*q[:5],250,*q[6:]);v,a=reserve_check(r);assert v==0 and a[0][1][2]&128

def dead_compact():
 r=pool()
 for i in (0,9,21,39):q=r[i];r[i]=(*q[:8],q[8]|(32 if i&1 else 64),*q[9:])
 v,a=reserve_check(r,overflow=128,pending=(81,89,19,4,10));assert v is None and len(a)==36

def own_pool():return [rec(c,row=2+i,dep=10+c*3+i)for c in range(20)for i in range(2)]
def own_nearer():
 r=own_pool();v,a=reserve_check(r,receiver=19,depth=5);assert v==39 and sum(c==19 for c,f in a)==1

def own_equal():
 r=own_pool();v,a=reserve_check(r,receiver=19,depth=r[-1][5]);assert v is None and len(a)==40

def wrongattr():
 r=pool();v,a=reserve_check(r,current=[(c,row,t,attr|8)for c,row,t,attr in coarse(r)]);assert v is None

def foreign_lineage():
 r=pool();q=r[5];r[5]=(*q[:6],18,*q[7:]);v,a=reserve_check(r);assert v==3,('must refuse deeper foreign-cell donors',v)

def current_lineage():
 r=pool();q=r[5];r[5]=(*q[:6],18,q[7],16,*q[9:]);v,a=reserve_check(r);assert v==7

def tail_recomputed():
 r=own_pool();q=r[0];r[0]=(*q[:5],200,*q[6:]);seed(r,current=coarse(r));g.memory[0xc100]=1
 offer(0,97,98,depth=2,light=1);cols=invariant(40);assert len(cols[0])==2
 labels=[(c,f[5])for c,f in actual()];assert labels[-1]==(0,2) and(0,200)not in labels
 assert g.memory[1,0xa0ce]==255,'writer not acknowledged'

def rightedge_width4():
 r=pool();seed(r,current=coarse(r));offer(19,97,98,depth=2,width=4,light=1);cols=invariant(40);assert len(cols[19])==1;assert all(c<20 for c,f in actual())

for name,fn in [('coarse-backed-donation',donation),('zero-coarse-refusal',no_coarse),('donor-minimum-two',donor_two),('texture-protected',textured),('slotzero-pending-retag',slot_zero),('dead-compaction-owner-writer-flags',dead_compact),('owncolumn-strict-nearer',own_nearer),('owncolumn-equal-refusal',own_equal),('coarse-attr-exact-refusal',wrongattr),('foreign-lineage-refusal',foreign_lineage),('existing-current-lineage',current_lineage),('queue-tail-recomputed',tail_recomputed),('rightedge-width4',rightedge_width4)]:test(name,fn)
rng=random.Random(9029)
for i in range(160):
 def randomcase(i=i):
  r=pool();rng.shuffle(r)
  for j,q in enumerate(r):r[j]=(*q[:5],1+j,*q[6:])
  if i%3==0:
   for j in rng.sample(range(40),rng.randrange(1,8)):
    q=r[j];r[j]=(*q[:8],q[8]|32,*q[9:])
  reserve_check(r,receiver=rng.choice([17,18,19]),depth=rng.randrange(1,80),overflow=128 if i&1 else 0,pending=(81,87,12,4,21))
 test('random-ordered-compaction-'+str(i),randomcase)

def pending_false():reserve_check(pool(),pending_active=False)
def same_depth_newest():
 r=pool()
 for i in(0,3,7):q=r[i];r[i]=(*q[:5],200,*q[6:])
 v,a=reserve_check(r);assert v==7

def no_mutation_invalid():
 for receiver,count,owner in[(20,40,2),(255,40,2),(19,41,2),(19,63,2),(19,39,2),(19,40,3)]:
  r=pool();seed(r,current=coarse(r));g.memory[0xc108]=0;g.memory[1,0xa0cc]=count;g.memory[1,0xa0cd]=owner
  before=(bytes(g.memory[1,0xa090:0xa0d3]),bytes(g.memory[0xd000:0xd400]))
  assert call(7,span=receiver|(5<<8))==0
  assert before==(bytes(g.memory[1,0xa090:0xa0d3]),bytes(g.memory[0xd000:0xd400])),('invalid mutated',receiver,count,owner)

def pair_pool(top_duplicate=False):
 r=pool();r[-1]=rec(19,row=10 if top_duplicate else 4,lo=1,hi=8 if top_duplicate else 2,dep=5 if top_duplicate else 90)
 return r

def short_pair_snapshot():
 r=pair_pool();seed(r,current=coarse(r));offer(19,81,90,depth=5,light=1,rows=1);cols=invariant(40)
 assert len(cols[19])==3,('second boundary starved',cols[19])
 entries=[fields(i)for i in cols[19]]
 assert [(v[0]&15,v[1]&63,v[5])for v in entries]==[(4,9,90),(10,57,5),(11,8,5)],entries
 assert not any(v[0]&32 for v in entries),'coherent pair conflicted'
 assert links()[2]&128 and g.memory[1,0xa0ce]==255

def duplicate_avoids_donation():
 r=pair_pool(True);seed(r,current=coarse(r));offer(19,81,90,depth=5,light=1,rows=1);cols=invariant(40)
 assert len(cols[19])==2
 assert sum(c==0 for c,f in actual())==7,'duplicate consumed a donation'

def donation_painter_preserves_victim():
 r=pool();victim,observed=reserve_check(r)
 assert victim==7
 cell=r[victim][1]*32+r[victim][0]
 survivors=[q for i,q in enumerate(r)if i!=victim and q[:2]==r[victim][:2]]
 expected=compose(DEPTH_BASE+1,survivors)
 call(5)
 published=[g.memory[3,0xba00+2*i]+256*g.memory[3,0xba01+2*i]for i in range(g.memory[0xc120])]
 assert cell in published,('surviving cell not published',cell,published)
 idx=published.index(cell);got=list(g.memory[3,0xbc00+16*idx:0xbc10+16*idx]);assert got==expected,('donor coarse erased',got,expected)
 # Dropped victim's unrefined row retains the actual pre-existing coarse bytes.
 assert got[14:16]==bg(DEPTH_BASE+1)[14:16],('victim row erased',got)

for name,fn in [('pending-false-preserved',pending_false),('equal-depth-newest-donor',same_depth_newest),('invalid-count-owner-receiver-failclosed',no_mutation_invalid),('short-pair-initialcount-snapshot',short_pair_snapshot),('duplicate-no-unneeded-donation',duplicate_avoids_donation),('compositor-retains-materialized-victim',donation_painter_preserves_victim)]:test(name,fn)


def same_shader_uncertified_refusal():
 r=[(*q[:11],False)for q in pool()];v,a=reserve_check(r,current=coarse(r));assert v is None and len(a)==40

def skip_uncertified_deeper():
 r=pool();q=r[7];r[7]=(*q[:5],250,*q[6:11],False);v,a=reserve_check(r);assert v==6 and any(f[5]==250 for c,f in a)

def enqueue_certificate():
 for mode in(0,1,3):
  for begin,rows in[(0,0),(10,0),(10,1),(11,1),(9,3)]:
   fixture();g.memory[0xffd2]=begin;offer(7,81,90,depth=60,light=1,rows=rows,mode=mode)
   cols=invariant();assert len(cols[7])==(1 if rows>=2 else 2)
   for slot in cols[7]:
    f=fields(slot);row=f[0]&15;expected=bool(mode&1)and begin<=row<begin+rows
    assert bool(f[1]&64)==expected,('certificate',mode,begin,rows,f)

def clip_certificate():
 r=[rec(7,row=10,lo=1,hi=7,dep=80,cert=True)];seed(r);g.memory[0xffa8]=7;g.memory[0xd1bc]=1;g.memory[0xce03]=20
 call(2,span=80|(84<<8));assert fields(0)[1]&64 and fields(0)[1]&63==52

def real_same_shader_zero_coarse():
 fixture();cell=10*32+7;g.memory[0xd000+cell]=17;g.memory[0xd200+cell]=6;g.memory[0xffd2]=10
 offer(7,81,82,depth=60,light=1,rows=1)
 assert fields(0)[1]&64,'real coarse writer missing certificate'
 g.memory[0xd000+cell]=DEPTH_BASE+1;g.memory[0xd200+cell]=6
 offer(7,84,85,depth=120,light=1,rows=0)
 assert len(invariant()[7])==2
 assert not fields(1)[1]&64,('zero-coarse captured older shader',fields(1))
 assert fields(1)[3]==17,'known writer lineage lost'

for name,fn in [('uncertified-over-same-shader-refusal',same_shader_uncertified_refusal),('uncertified-deeper-donor-skipped',skip_uncertified_deeper),('actual-enqueue-coarse-certificate-range-modes',enqueue_certificate),('clip-preserves-coarse-certificate',clip_certificate),('real-older-ack-shader-zero-coarse-refusal',real_same_shader_zero_coarse)]:test(name,fn)


def fine_fixture(valid,risers,lo=3,hi=6,row=10,flags=0,bin=60,scale=65535,dry=(255,255),low_scale=65535):
 seed([rec(7,row=row,lo=lo,hi=hi,dep=bin,flags=flags)])
 g.memory[3,0xaec0:0xaed0]=[0]*16;g.memory[3,0xae90:0xaea0]=[0]*16;g.memory[3,0xae80:0xae90]=[0]*16
 if 7<=row<14:
  for half in(0,1):
   at=row-7+half*8;g.memory[3,0xaec0+at]=valid[half];g.memory[3,0xae90+at]=risers[half];g.memory[3,0xae80+at]=dry[half]
 g.memory[3,0xafc8:0xafcc]=[low_scale&255,(low_scale>>8)&255,0,0]
 return (scale,7)

def fine_check(valid,risers,lo=3,hi=6,row=10,flags=0,bin=60):
 scale,col=fine_fixture(valid,risers,lo,hi,row,flags,bin);before=fields(0);call(3,span=scale,col=col)
 expected=not(flags&96)and 7<=row<14 and all(all((valid[h]>>y)&1 and not((risers[h]>>y)&1)for y in range(8)if not lo<=y<hi)for h in(0,1))
 after=fields(0)
 assert bool(after[0]&16)==(bool(flags&16)or expected),('fine ownership',valid,risers,lo,hi,row,flags,before,after,expected)
 assert before[1:]==after[1:],'fine grant changed shape/style/depth'
 assert bytes(g.memory[3,0xaac0:0xab10])==bytes(80),'farther floor changed occlusion mask'

fine_vectors=[('bothhalves-outside-covered',(199,199),(0,0)),('one-outside-pixel-missing',(198,199),(0,0)),('otherhalf-missing',(199,198),(0,0)),('riser-outside-refusal',(199,199),(1,0)),('riser-inside-irrelevant',(255,255),(56,56)),('onehalf-only',(255,0),(0,0)),('failedpublish-emptyvalid',(0,0),(0,0))]
for name,valid,risers in fine_vectors:test('fine-background-'+name,lambda valid=valid,risers=risers:fine_check(valid,risers))
for row in(0,6,7,13,14):test('fine-row-bound-'+str(row),lambda row=row:fine_check((255,255),(0,0),row=row))
for flag in(16,32,64):test('fine-existing-flags-'+str(flag),lambda flag=flag:fine_check((255,255),(0,0),flags=flag))
# Captured actual case246 native masks and face intervals.
test('fine-case246-row8-valid3F-spanC0',lambda:fine_check((63,63),(0,0),lo=6,hi=8,row=8))
test('fine-case246-row9-validFE-span01',lambda:fine_check((254,254),(0,0),lo=0,hi=1,row=9))
for i in range(160):
 def randomfine(i=i):
  lo=rng.randrange(8);hi=rng.randrange(lo+1,9);valid=(rng.randrange(256),rng.randrange(256));risers=(rng.randrange(256),rng.randrange(256));fine_check(valid,risers,lo,hi,bin=rng.choice([0,1,2,60,128,255]))
 test('fine-coverage-oracle-'+str(i),randomfine)
for i in range(320):
 def maskparity(i=i):
  lo=rng.randrange(8);hi=rng.randrange(lo+1,9);row=rng.randrange(7,14);bin=rng.randrange(256);scale=rng.randrange(65536);low=rng.randrange(65536);valid=(rng.randrange(256),rng.randrange(256));risers=(rng.randrange(256),rng.randrange(256));dry=(rng.randrange(256),rng.randrange(256));args=(valid,risers,lo,hi,row,0,bin,scale,dry,low)
  fine_fixture(*args);call(8,span=scale,col=7);legacy=bytes(g.memory[3,0xaac0:0xab10])
  fine_fixture(*args);call(3,span=scale,col=7);actualmask=bytes(g.memory[3,0xaac0:0xab10]);assert actualmask==legacy,('depthmasks changed',i,args,list(legacy),list(actualmask))
 test('fine-legacy-depth-mask-parity-'+str(i),maskparity)

def aligned_top_snapshot():
 for started in(1,2):
  r=pool()
  for j in range(started):r[-1-j]=rec(19,row=3+j,dep=90+j,cert=False)
  seed(r,current=coarse(r));g.memory[0xffd2]=10
  offer(19,80,90,depth=5,light=1,rows=1)
  cols=invariant(40)
  assert len(cols[19])==2,('alignedtop receiving snapshot',started,cols[19])
  if started==1:
   assert len(cols[0])==7,'bottom-only offer failed to donate'
   assert [(fields(i)[0]&15,fields(i)[1]&63,fields(i)[5])for i in cols[19]]==[(3,9,90),(11,8,5)]
  else:
   assert len(cols[0])==8,'alignedtop misclassified existing2 as starved'
   assert sorted(fields(i)[5]for i in cols[19])==[90,91],'uncertified own face was replaced'

test('aligned-top-first-real-bottom-uses-initial-count',aligned_top_snapshot)

report=dict(status='FAIL'if failures else'PASS',checked=len(checks)+len(failures),passed=len(checks),failed=len(failures),checks=checks,failures=failures,source_sha256=hashlib.sha256(s.encode()).hexdigest(),helper_sha256=hashlib.sha256(fun(s,'reserve_flat_face').encode()).hexdigest(),header_sha256=hashlib.sha256(h.encode()).hexdigest(),rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),legacy_depth_mask_sha256=hashlib.sha256((ROOT/'experiments/fixtures/flat-floor-clip-v28.inc').read_bytes()).hexdigest(),scope='Literal production fine-background proof and reserve helper plus queue/reset/painter/clip/stamp compiled in native isolated cartridge. Independent Python eligibility/order/field oracle; exact writer/owner/pixels/mask/SP/bank/canary preservation. No actual fullgame or visual acceptance claim.')
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items()if k!='checks'}),flush=True);g.stop(save=False)
assert not failures,failures
