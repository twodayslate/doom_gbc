/* Exhaustive hosted check for the generated, quadrant-compressed aim bounds.
   Compile with the same aim_bounds.inc used by the native ROM:
     cc -O3 -DAIM_BOUNDS_HEADER='"/absolute/path/to/aim_bounds.inc"' 
        experiments/verify_aim_bounds.c -o /tmp/verify_aim_bounds
     /tmp/verify_aim_bounds
   Enumerates 1,412,890,880 original-square positions and checks another ten
   million randomized split-dot, radius, all-yaw and wrapped-world cases. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "../plugins/phobos/engine/include/sin128.inc"
#ifndef AIM_BOUNDS_HEADER
#error "Define AIM_BOUNDS_HEADER to the generated aim_bounds.inc path"
#endif
#include AIM_BOUNDS_HEADER

static int dot(int16_t x,int8_t c,int16_t y,int8_t s) {
    int16_t hi=(x>>3)*c+(y>>3)*s;
    int16_t lo=(hi&7)*8+(x&7)*c+(y&7)*s;
    return (hi>>3)+(lo>>6);
}
static uint32_t rng=872901;
static uint32_t random32(void) { rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng; }
int main(void) {
    const int ranges[]={64,65,1050,2048};
    uint64_t checked=0,accepted=0;
    /* A quarter-turn rotation preserves D and S exactly on the integer
       lattice, so exhaustive base-quadrant checking covers every heading. */
    for(int yaw=0;yaw<256;++yaw) {
        if(sin128[(yaw+128)&255]!=-sin128[yaw]) {
            printf("FAIL sine symmetry yaw=%d\n",yaw);return 4;
        }
    }
    for(int ri=0;ri<4;++ri) {
        const int range=ranges[ri],limit=range+32;
        for(int yaw=0;yaw<64;++yaw) {
            const int c=sin128[yaw+64],s=sin128[yaw];
            int xmin=aim_bounds[ri][yaw][0],xmax=xmin+aim_bounds[ri][yaw][1];
            int ymin=aim_bounds[ri][yaw][2],ymax=ymin+aim_bounds[ri][yaw][3];
            /* Every first-quadrant lattice coordinate, including the original
               square boundary; radius30 monotonically envelopes all radii. */
            for(int y=-limit;y<=limit;++y) {
                for(int x=-limit;x<=limit;++x) {
                    int z=(x*c+y*s)>>6;
                    if(z < -30 || z>range+30)continue;
                    int side=(y*c-x*s)>>6,q=(z>>3)+60;
                    if(side < -q || side>q)continue;
                    ++accepted;
                    if(x<xmin || x>xmax || y<ymin || y>ymax) {
                        printf("FAIL range=%d yaw=%d x=%d y=%d z=%d side=%d box=%d,%d,%d,%d\n",range,yaw,x,y,z,side,xmin,xmax,ymin,ymax);return 1;
                    }
                }
            }
            checked+=(uint64_t)(2*limit+1)*(2*limit+1);
        }
        printf("range=%d cumulative coordinates=%llu accepted=%llu\n",range,(unsigned long long)checked,(unsigned long long)accepted);fflush(stdout);
    }
    for(int i=0;i<10000000;++i) {
        int ri=random32()%4,yaw=random32()%256,r=(int[]){10,20,24,30}[random32()%4];
        int range=ranges[ri],lim=range+32;
        int x=(int)(random32()%(2*lim+1))-lim,y=(int)(random32()%(2*lim+1))-lim;
        int c=sin128[(yaw+64)&255],s=sin128[yaw];
        int z=dot(x,c,y,s),side=dot(y,c,-x,s);
        if(z!=((x*c+y*s)>>6) || side!=((y*c-x*s)>>6)) {
            printf("FAIL dot yaw=%d x=%d y=%d\n",yaw,x,y);return 2;
        }
        const int16_t *b=aim_bounds[ri][yaw&63];
        int xmin=b[0],ymin=b[2],xs=b[1],ys=b[3];
        switch(yaw>>6) {
            case 1:xmin=-b[2]-b[3];ymin=b[0];xs=b[3];ys=b[1];break;
            case 2:xmin=-b[0]-b[1];ymin=-b[2]-b[3];break;
            case 3:xmin=b[2];ymin=-b[0]-b[1];xs=b[3];ys=b[1];break;
        }
        int original=z>=-r && z<=range+r && side>=-((z>>3)+2*r) && side<=((z>>3)+2*r);
        if(original) {
            for(int p=0;p<4;++p) {
                /* Random absolute camera poses verify unsigned wrapping of
                   the native iterator's world-space width comparisons. */
                uint16_t px=random32(),py=random32(),tx=px+x,ty=py+y;
                uint16_t bx=px+xmin,by=py+ymin;
                if((uint16_t)(tx-bx)>xs || (uint16_t)(ty-by)>ys) {
                    printf("FAIL wrapped bbox yaw=%d x=%d y=%d\n",yaw,x,y);return 3;
                }
            }
        }
    }
    puts("PASS exhaustive quadrant bounds, exact split dot and 10M random all-yaw/radius/wrapped-world checks");
    return 0;
}
