/* Host-only check of the packed ROM against the previous exact collision
   test. Usage: check_combat_footprints game.gbc width1 height1 ... width9 height9 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>

static uint8_t rom[512 * 16384];
static int word(const uint8_t *p) { return p[0] + 256*p[1]; }

static int touches(const uint8_t *p, int x, int y, int bx, int by, int radius) {
    int left = (x & 127)+32, top = (y & 127)+32;
    if (left+radius-1 < p[0] || left-radius >= p[1] ||
        top+radius-1 < p[2] || top-radius >= p[3]) return 0;
    int nx = (int16_t)word(p+8), ny = (int16_t)word(p+10);
    if (nx && ny) {
        int side = nx*(bx+x-word(p+4)) + ny*(by+y-word(p+6));
        if (abs(side) >= radius*(nx+abs(ny))) return 0;
    }
    return 1;
}

int main(int argc, char **argv) {
    assert(argc==20);
    FILE *f=fopen(argv[1],"rb");
    assert(f && fread(rom,1,sizeof rom,f)==sizeof rom);
    assert(fgetc(f)==EOF);
    fclose(f);
    for (int m=0; m<9; m++) {
        int width=atoi(argv[2+2*m]), height=atoi(argv[3+2*m]);
        const uint8_t *bank = rom+16384*(440+m);
        int checks[3]={0};
        for (int block=0; block<width*height; block++) {
            int bx = block%width*128, by = block/width*128;
            const uint8_t *dir = rom+(274+m)*16384+block*3;
            const uint8_t *list = rom+(dir[0]+256)*16384+(word(dir+1)&16383);
            int row=word(bank+16382-2*block)-16384;
            assert(row>=0 && row+16<=16384-2*width*height);
            for (int cell=0; cell<64; cell++) {
                int result = (bank[row+cell/4] >> (2*(cell%4)))&3;
                assert(result<3);
                if (result==0) continue;
                /* Overlap is monotone in radius. A line missed by the largest
                   body misses all. A solid hit by the smallest blocks all. */
                int radius = result==1 ? 30 : 20;
                for (int offset=0; offset<256; offset++) {
                    int x=cell%8*16 + offset%16;
                    int y=cell/8*16 + offset/16;
                    int hit=0;
                    for (int i=0; i<*list; i++) {
                        const uint8_t *p=list+1+15*i;
                        if (result==2 && p[13]!=255 && !(p[14]&3)) continue;
                        if (touches(p,x,y,bx,by,radius)) { hit=1; break; }
                    }
                    if (hit!=(result==2)) {
                        fprintf(stderr,"Mission %d, block %d, cell %d, offset %d, code %d\n",
                                m+1,block,cell,offset,result);
                        return 1;
                    }
                    checks[result]++;
                }
            }
        }
        printf("%d %d %d\n",m+1,checks[1],checks[2]);
    }
    return 0;
}
