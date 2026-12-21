#pragma bank 255
#include "doom.h"
#define FLAT_FACE_FIELDS
#define FLAT_FACE_LISTS
#include "flat_faces.h"
#include "door_shades.inc"
#include "plane_palette.h"
#include "flat_face_contrast.h"
#define DMA_TILE ((uint8_t *)0xbf80u)
/* Fine CUT_ROWS has expired before this pass. Grille and actor row packing
   initialize their AF00 scratch after it. Keep these pixels off the shared
   interrupt stack; nested atlas/remap/publication and PCM do not use AF00. */
#define FACE_TILE ((uint8_t *)0xaf00u)
void read_flat_background(uint16_t id_attr) BANKED;
void remap_flat_pixels(uint8_t *pixels, uint16_t code) BANKED;
void publish_flat_face(uint16_t cell, uint8_t palette) BANKED;

static uint8_t matches_flat_background(uint8_t slot,uint16_t cell) {
    uint8_t style=*flat_face_field(slot,2)&127;
    return (PERF_TILES[cell]==*flat_face_field(slot,3) &&
            PERF_ATTR[cell]==*flat_face_field(slot,4)) ||
        (PERF_TILES[cell]==DEPTH_TILE_BASE+(style>>3) &&
         (PERF_ATTR[cell]&7)==(style&7) && !(PERF_ATTR[cell]&8));
}

uint8_t flat_faces_active(void) BANKED {
    uint8_t bank=SVBK_REG;
    SVBK_REG=G.performance_buffer;
    uint8_t active=FLAT_FACE_PENDING&128;
    SVBK_REG=bank;
    return active;
}

/* Refine only a plain wall's actual partial rows. Read the background saved
   before the coarse fill so no wall shade leaks onto the adjacent floor.
   The existing allocator, page ownership, and cache protocol also apply to
   these tiles. The consumed/overflow flags remain visible until draw_planes
   resets the queue, allowing emulator audits to detect bounded fallback. */
void paint_flat_faces(void) BANKED {
    flush_flat_face_writer(3);
    if (!(FLAT_FACE_PENDING&128)) return;
    FLAT_FACE_PENDING&=127;
    FLAT_CONTRAST_VALID=0;
    for (uint8_t col=0;col<20;++col) {
        for (uint8_t first=flat_face_first(col,3);first<FLAT_FACE_SLOTS;
             first=flat_face_next(first,3)) {
            uint8_t record=*flat_face_field(first,0);
            if (record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT)) continue;
            uint8_t row=record&15;
            uint16_t cell=(uint16_t)row*32+col;
            uint8_t base=FLAT_FACE_NONE,current=0,matches=0,lineage=1;
            for (uint8_t slot=first;slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
                uint8_t other=*flat_face_field(slot,0);
                if ((other&15)!=row || (other&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT))) continue;
                *flat_face_field(slot,0)=other|FLAT_FACE_CONSUMED;
                if ((uint16_t)*flat_face_field(slot,5)*4u>G.depth[col*2]+4u) continue;
                if (base==FLAT_FACE_NONE) base=slot;
                else if (*flat_face_field(slot,3)!=*flat_face_field(base,3) ||
                         *flat_face_field(slot,4)!=*flat_face_field(base,4)) lineage=0;
                current|=other&FLAT_FACE_CURRENT_BG;
                if (matches_flat_background(slot,cell)) matches=1;
            }
            /* Publish every disjoint interval in this cell together. An
               unproven foreign background never acquires ownership merely
               because another fragment happens to share its tile row. */
            if (base==FLAT_FACE_NONE || (!current && (!matches || !lineage))) continue;
            uint8_t old=current ? PERF_TILES[cell] : *flat_face_field(base,3);
            uint8_t attr=current ? PERF_ATTR[cell] : *flat_face_field(base,4);
            uint8_t palette=attr&7,painted=0;
            read_flat_background((uint16_t)attr*256u+old);
            for (uint8_t slot=first;slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
                uint8_t other=*flat_face_field(slot,0);
                if ((other&15)!=row || (other&FLAT_FACE_CONFLICT) ||
                    (uint16_t)*flat_face_field(slot,5)*4u>G.depth[col*2]+4u) continue;
                uint8_t shape=*flat_face_field(slot,1),style=*flat_face_field(slot,2)&127;
                uint8_t light=style>>3,wall=style&7;
                uint8_t lo=shape&7,hi=((shape>>3)&7)+1;
                uint8_t left=FLAT_FACE_FLOOR_MASKS[slot*2],right=FLAT_FACE_FLOOR_MASKS[slot*2+1];
                uint8_t span=(1u<<hi)-(1u<<lo);
                if ((left&right&span)==span) continue;
                uint8_t same=0;
                for (uint8_t attempt=0;attempt<2;++attempt) {
                    write_dither_tile(FACE_TILE,light);
                    FLAT_CONTRAST_CODE=0xe4;
                    if (wall!=palette) {
                        FLAT_CONTRAST_CODE=palette==PLANE_PALETTE_SLOT ? plane_palette_code(((uint16_t)palette<<8)|wall) : door_shades[((uint16_t)G.light<<6)+wall*8+palette];
                        remap_flat_pixels(FACE_TILE,FLAT_CONTRAST_CODE);
                    }
                    FLAT_CONTRAST_TOP=lo;FLAT_CONTRAST_END=hi;
                    FLAT_CONTRAST_LEFT=left;FLAT_CONTRAST_RIGHT=right;
                    FLAT_CONTRAST_LIGHT=light;FLAT_CONTRAST_PALETTE=palette;
                    adapt_flat_face();
                    same=1;
                    for (uint8_t y=lo;y<hi;++y) {
                        uint8_t bit=1u<<y,mask=(left&bit ? 0 : 240)|(right&bit ? 0 : 15);
                        if (((FACE_TILE[y*2]^DMA_TILE[y*2])|(FACE_TILE[y*2+1]^DMA_TILE[y*2+1]))&mask) same=0;
                    }
                    if (!same || attempt) break;
                    light=light>=2 ? light-2 : light+2;
                }
                if (same) continue;
                painted=1;
                if (!(left|right)) memcpy(DMA_TILE+lo*2,FACE_TILE+lo*2,(hi-lo)*2);
                else for (uint8_t y=lo;y<hi;++y) {
                    uint8_t bit=1u<<y,mask=(left&bit ? 0 : 240)|(right&bit ? 0 : 15);
                    DMA_TILE[y*2]=(DMA_TILE[y*2]&~mask)|(FACE_TILE[y*2]&mask);
                    DMA_TILE[y*2+1]=(DMA_TILE[y*2+1]&~mask)|(FACE_TILE[y*2+1]&mask);
                }
            }
            if (painted) publish_flat_face(cell,palette);
        }
    }
}
