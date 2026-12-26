#pragma bank 255
#include "doom.h"
#include "shared_tiles.h"
#include "shared_slots.inc"

/* Shared Tiles uses hardware actors. Keep a distinct ramp for the
   liquid and the brown bank so a dark room cannot erase the boundary. */
static const uint16_t hazard[4]={
    RGB(3,3,2), RGB(8,6,4), RGB(1,5,1), RGB(2,8,1)
};
static const Rom atlas={498-256,(const uint8_t *)0xc000u};

/* video_game loads the signed BG tiles with the LCD off. Limit atomic
   high-bank transfers so the PCM timer can run between groups. */
void load_shared_tiles(void) BANKED {
    uint16_t colors[20];
    VBK_REG=1;
    memcpy((void *)0x8e20u,(void *)0x9570u,16); /* panel 87 -> 226 */
    for (uint8_t n=0;n<sizeof(shared_runs);n+=4) {
        const uint8_t *range=shared_runs+n;
        VBK_REG=range[0];
        uint8_t *dst=(uint8_t *)0x9000u + (int16_t)(int8_t)range[1]*16;
        uint16_t src=(uint16_t)range[2]<<4;
        uint8_t remaining=range[3];
        do {
            uint8_t count=remaining>4 ? 4 : remaining;
            uint8_t bytes=count<<4;
            copy_rom(&atlas,src,dst,bytes);
            src+=bytes;
            dst+=bytes;
            remaining-=count;
        } while (remaining);
    }
    VBK_REG=0;
    copy_rom(&atlas,240u*16u,colors,sizeof(colors));
    /* Keep steel on 2, blue on 3 and the relit neutral ramp on 5.
       Logical order matches NATIVE_COLORS in tile-lab/shared.py. */
    set_bkg_palette(5,1,colors);
    set_bkg_palette(2,1,colors+4);
    set_bkg_palette(1,1,colors+8);
    set_bkg_palette(0,1,colors+12);
    set_bkg_palette(3,1,colors+16);
    set_bkg_palette(6,1,hazard);
}

/* The foreground compositor can borrow any bank-zero slot. Its read
   for both transparency and retirement must match the installed tile. */
uint8_t read_shared_tile(uint8_t id, uint8_t *pixels) BANKED {
    uint8_t index=shared_restore[id];
    if (index==255) return 0;
    copy_rom(&atlas,(uint16_t)index<<4,pixels,16);
    return 1;
}
