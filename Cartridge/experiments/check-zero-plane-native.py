"""Exercise literal zero-plane construction and native angular sampling on GBC."""
from pathlib import Path
import subprocess,sys,json,hashlib
root=Path(__file__).resolve().parents[1];src=(root/'plugins/phobos/engine/src/states/plane_edges.c').read_text()
def take(a,b):return src[src.index(a):src.index(b,src.index(a))]
head='''#include <gb/gb.h>
#include <stdint.h>
#include <string.h>
#define NAKED __naked
#define BANKED __banked
#define NONBANKED __nonbanked
typedef struct {uint8_t bank;const uint8_t*ptr;}Rom;
typedef struct{int16_t ax,ay,bx,by;int8_t nx,ny;uint8_t front,back;}PlaneBoundary;
typedef struct{int8_t floor,ceil,open_ceil;uint8_t flags,lock,palette,tag,light_ramp;}Sector;
typedef struct{int32_t q,step;uint8_t near,far,start,end,floor,priority;}ProjectedPlane;
#define SECT ((Sector*)0xc500u)
#define PLANES ((ProjectedPlane*)0xa800u)
#define PLANE_COUNT (*(uint8_t*)0xae7au)
#define LAST_COLUMN (*(uint8_t*)0xae7bu)
#define AX (*(int16_t*)0xaf50u)
#define AY (*(int16_t*)0xaf52u)
#define BX (*(int16_t*)0xaf54u)
#define BY (*(int16_t*)0xaf56u)
#define EDGE ((PlaneBoundary*)0xaf60u)
#define CS (*(int8_t*)0xaf16u)
#define SN (*(int8_t*)0xaf17u)
#define ALONG (*(int16_t*)0xaf48u)
#define ACROSS (*(int16_t*)0xaf4au)
#define QBASE (*(int32_t*)0xaf0cu)
#define QSTEP (*(int32_t*)0xaf10u)
void copy_rom(const Rom*r,uint16_t off,void*dst,uint16_t n) NONBANKED{r;n;*(uint8_t*)dst=(uint8_t)(off^(off>>8));}
'''
head+=(root/'plugins/phobos/engine/include/sin128.inc').read_text()
head+='#define SCALE_INPUT (*(int32_t*)0xaf38u)\n#define SCALE_FACTOR (*(int8_t*)0xaf3cu)\n'+(root/'plugins/phobos/engine/include/shore_math.inc').read_text()+'\n'+take('static int32_t scale_plane','static int32_t divide_plane')
body=take('static const Rom plane_inverse_source','/* Exact signed division')+take('static void append_zero_plane','/* Project each finite')+take('static void column_depths','/* A raster cell')
tail=r'''
static const int8_t normals[][2]={{1,0},{0,1},{1,1},{-1,1},{127,-128}};
static void fail(uint8_t c,uint16_t i,uint8_t j){*(uint16_t*)0xcff1u=i;*(uint8_t*)0xcff3u=j;*(uint8_t*)0xcff0u=c;while(1);}
void main(void){
 disable_interrupts();ENABLE_RAM;SWITCH_RAM(3);memset(SECT,0,8u*32u);SECT[17].floor=0;SECT[17].palette=1;SECT[29].floor=8;SECT[29].palette=6;
 for(uint8_t n=0;n<5;++n)for(uint16_t yaw=0;yaw<256;++yaw){
  *(uint8_t*)0xcff5u=n;*(uint8_t*)0xcff6u=yaw;int8_t nx=normals[n][0],ny=normals[n][1];EDGE->nx=nx;EDGE->ny=ny;EDGE->front=17;EDGE->back=29;CS=sin128[(uint8_t)(yaw+64)];SN=sin128[(uint8_t)yaw];
  for(uint8_t width=1;width<=4;width*=2){
   AX=-2*(int16_t)ny;AY=2*(int16_t)nx;BX=3*(int16_t)ny;BY=-3*(int16_t)nx;PLANE_COUNT=0;append_zero_plane();if(PLANE_COUNT!=2)fail(2,yaw,n);
   if(PLANES[0].near!=29||PLANES[0].far!=17||PLANES[1].near!=17||PLANES[1].far!=29)fail(3,yaw,n);
   if(PLANES[0].priority||PLANES[1].priority||!PLANES[0].floor||!PLANES[1].floor)fail(4,yaw,n);
   LAST_COLUMN=255;*(uint8_t*)0xd1bcu=width;
   for(uint8_t col=0;col<20;++col){
    *(uint8_t*)0xffa8u=col;column_depths();int16_t x=8u*col+4u*width-80;int32_t dot=(int32_t)nx*(80L*CS-(int32_t)x*SN)+(int32_t)ny*(80L*SN+(int32_t)x*CS);
    uint8_t visible=x<80;if(((uint8_t*)0xb390u)[0]!=(visible&&dot>0)||((uint8_t*)0xb390u)[1]!=(visible&&dot<0))fail(5,yaw,col);
   }
  }
  AX=AY=0;BX=3*(int16_t)ny;BY=-3*(int16_t)nx;PLANE_COUNT=0;append_zero_plane();if(PLANE_COUNT)fail(6,yaw,n);
  AX=2*(int16_t)ny;AY=-2*(int16_t)nx;PLANE_COUNT=0;append_zero_plane();if(PLANE_COUNT)fail(7,yaw,n);
 }
 for(uint16_t i=0;i<1000;++i){
  int32_t q=(int32_t)i*283L-5000L;PLANE_COUNT=1;PLANES[0].q=q;PLANES[0].step=0;PLANES[0].start=0;PLANES[0].end=160;PLANES[0].priority=1;LAST_COLUMN=255;*(uint8_t*)0xffa8u=0;*(uint8_t*)0xd1bcu=1;column_depths();uint8_t expected=q<512?0:q>=131072L?1:(uint8_t)((uint16_t)(q>>4)^((uint16_t)(q>>4)>>8));if(*(uint8_t*)0xb390u!=expected)fail(8,i,0);
 }
 *(uint8_t*)0xcff0u=165;while(1);
}
'''
p=root/'build/edge-join-audit/zero-plane-native.c';p.write_text(head+body+tail);rom=p.with_suffix('.gbc');subprocess.run([str(Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc'),'-Wm-yt0x1E','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(rom),str(p)],check=True)
from pyboy import PyBoy
g=PyBoy(str(rom),window='null');g.set_emulation_speed(0)
for f in range(100000):
 g.tick(1,False)
 if g.memory[0xcff0]in(165,2,3,4,5,6,7,8):break
report={'status':g.memory[0xcff0],'failure_index':int.from_bytes(bytes(g.memory[0xcff1:0xcff3]),'little'),'failure_subindex':g.memory[0xcff3],'yaw_angles':256,'normals':5,'post_widths':[1,2,4],'angular_native_samples':256*5*3*20*2,'endpoint_and_outside_rejections':256*5*2,'ordinary_depth_parity':1000,'source_sha256':hashlib.sha256(body.encode()).hexdigest(),'ticks':f};p.with_suffix('.json').write_text(json.dumps(report,indent=2));print(report);assert report['status']==165;g.stop(save=False)
