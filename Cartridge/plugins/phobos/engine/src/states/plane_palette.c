#pragma bank 255
#include "plane_palette.h"
#include "plane_memory.h"
#define FLAT_FACE_FIELDS
#include "flat_faces.h"
#define PALETTE_SCRATCH PLANE_RETAINED_SAFE
void remap_flat_pixels(uint8_t *pixels,uint16_t code) BANKED;

#include "plane_palette_codes.inc"
static const uint8_t palette_bits[]={1,2,4,8,16,32,64,128};

/* Scan only visible cells; twelve hidden columns contain unrelated metadata.
   Keeping the row pointer in HL avoids per-cell 16-bit C address arithmetic. */
static uint8_t world_palette_mask(void) NAKED {
    __asm
        ld hl,#0xd200
        ld c,#14
        ld e,#0
53600$:
        ld b,#20
53601$:
        ld a,(hl+)
        and #7
        push hl
        ld hl,#_palette_bits
        add l
        ld l,a
        jr nc,53602$
        inc h
53602$:
        ld a,(hl)
        or e
        ld e,a
        pop hl
        dec b
        jr nz,53601$
        ld a,l
        add #12
        ld l,a
        jr nc,53603$
        inc h
53603$:
        dec c
        jr nz,53600$
        ld a,e
        ret
    __endasm;
}

static uint8_t mapped_actor_palette(uint8_t shade) {
    static const uint8_t map[]={0,1,2,4,4,3,0,1};
    return shade==G.palette_next ? 6 : map[shade];
}
static void read_palette(uint8_t palette,uint8_t object,uint8_t *out) {
    if (!object && palette==6 && G.palette_next!=255) {
        memcpy(out,G.overlay_colors,8);
        return;
    }
    uint16_t offset=object ? 64u+palette*8u :
        128u+((uint16_t)G.light<<6)+palette*8u;
    copy_rom(&G.images[3],offset,out,8);
    if (view_mode==VIEW_DITHERED) grayscale_palette(out,4);
}
void reset_plane_palettes(void) BANKED {
    uint8_t previous=SVBK_REG;
    SVBK_REG=2;PLANE_PALETTE_SLOT=PLANE_PALETTE_NONE;
    SVBK_REG=3;PLANE_PALETTE_SLOT=PLANE_PALETTE_NONE;
    SVBK_REG=previous;
}
/* Called after the actor palette manager and before any fine-plane writes.
   Reserve every destination that a pending native tile can select, including
   tile-specific blue shades; hardware-only actors use independent OBJ ramps. */
void prepare_plane_palette(const Billboard *pictures,uint8_t count) BANKED {
    /* Either fine shader can expose hazard absent from coarse attributes.
       Its world ramp must be restored before actors choose destinations. */
    if (*(uint8_t *)PLANE_FINE_ACTIVE_ADDR && G.palette_next!=255) {
        G.palette_next=G.sprite_back_next=255;
        read_palette(6,0,G.overlay_colors);
    }
    uint8_t red=PLANE_PALETTE_SLOT==PLANE_PALETTE_REQUEST_RED;
    if (PLANE_PALETTE_SLOT!=PLANE_PALETTE_REQUEST && !red) return;
    PLANE_PALETTE_SLOT=PLANE_PALETTE_NONE;
    /* A requested lease independently requires the original hazard ramp. */
    if (G.palette_next!=255) {
        G.palette_next=G.sprite_back_next=255;
        read_palette(6,0,G.overlay_colors);
    }
    /* Both registered plane shaders can publish their pure palette after
       this scan; masked solid bars use palette zero. */
    uint8_t used=1u|2u|32u|64u|world_palette_mask();
    uint8_t previous=VBK_REG;
    VBK_REG=1;
    for (uint8_t row=14;row<18;++row)
        for (uint8_t col=0;col<20;++col) {
            volatile uint8_t *attr=(uint8_t *)(0x9800u+(uint16_t)row*32+col);
            while (STAT_REG&2) {}
            used|=palette_bits[*attr&7];
            attr+=1024;
            while (STAT_REG&2) {}
            used|=palette_bits[*attr&7];
        }
    VBK_REG=previous;
    /* HUD key ownership is authoritative even before its map update. */
    if (G.keys&1) used|=8;
    /* A sub-tile face may not have written any visible coarse attribute.
       Its authored wall and saved background palettes still own their ramps. */
    for (uint8_t slot=0;slot<FLAT_FACE_SLOTS;++slot) {
        uint8_t record=*flat_face_field(slot,0);
        if (!(record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT))) {
            used|=palette_bits[*flat_face_field(slot,2)&7];
            used|=palette_bits[*flat_face_field(slot,4)&7];
        }
    }
    for (uint8_t i=0;i<count && used!=255;++i) {
        const Billboard *p=pictures+i;
        used|=palette_bits[mapped_actor_palette(p->palette)];
        if (view_mode && (p->palette==1 || p->palette==6)) used|=128;
        if (!p->raw) {
            uint8_t tiles=p->cols*p->rows;
            for (uint8_t tile=0;tile<tiles;tile+=8) {
                uint8_t n=tiles-tile;if(n>8)n=8;
                copy_rom(&p->image,2u+tile,PALETTE_SCRATCH,n);
                for (uint8_t k=0;k<n;++k)
                    if (PALETTE_SCRATCH[k]<8)
                        used|=palette_bits[mapped_actor_palette(PALETTE_SCRATCH[k])];
            }
        }
    }
    if (used==255) return;
    uint8_t slot=0;while(used&palette_bits[slot])++slot;
    PLANE_PALETTE_SLOT=slot;
    read_palette(5,0,PLANE_PALETTE_COLORS);
    /* Preserve exact gray-deck, slime and two neutral depth inks. */
    if (red) {
        PLANE_PALETTE_COLORS[6]=PLANE_PALETTE_COLORS[2];
        PLANE_PALETTE_COLORS[7]=PLANE_PALETTE_COLORS[3];
        PLANE_PALETTE_COLORS[2]=PLANE_PALETTE_COLORS[4];
        PLANE_PALETTE_COLORS[3]=PLANE_PALETTE_COLORS[5];
        PLANE_PALETTE_COLORS[4]=PLANE_PALETTE_COLORS[6];
        PLANE_PALETTE_COLORS[5]=PLANE_PALETTE_COLORS[7];
        if (view_mode==VIEW_DITHERED) {
            /* Hue alone cannot separate a lit feature from its ring. */
            PLANE_PALETTE_COLORS[6]=PLANE_PALETTE_COLORS[2];
            PLANE_PALETTE_COLORS[7]=PLANE_PALETTE_COLORS[3];
        } else {
            read_palette(4,0,PALETTE_SCRATCH);
            PLANE_PALETTE_COLORS[6]=PALETTE_SCRATCH[4];
            PLANE_PALETTE_COLORS[7]=PALETTE_SCRATCH[5];
        }
    } else {
        PLANE_PALETTE_COLORS[6]=PLANE_PALETTE_COLORS[4];
        PLANE_PALETTE_COLORS[7]=PLANE_PALETTE_COLORS[5];
        read_palette(6,0,PALETTE_SCRATCH);
        PLANE_PALETTE_COLORS[4]=PALETTE_SCRATCH[4];
        PLANE_PALETTE_COLORS[5]=PALETTE_SCRATCH[5];
    }
    /* The lease's four RGB555 inks are fixed by this exact light profile.
       Generated maps keep retained walls distinct from both floor colors
       without any RGB search in the frame loop. */
    uint8_t profile=G.light+(view_mode==VIEW_DITHERED ? 21 : 0);
    memcpy(PLANE_BG_TO_SLOT,red ? plane_red_palette_codes[profile] : plane_palette_codes[profile],24);
    PLANE_BG_TO_SLOT[slot]=PLANE_SLOT_TO_BG[slot]=0xe4;
    memcpy(PLANE_RETAINED_SAFE,red ? plane_red_palette_contrast[profile] : plane_palette_contrast[profile],8);
    PLANE_RETAINED_SAFE[slot]=15;
}
uint8_t plane_palette_code(uint16_t pair) BANKED {
    uint8_t source=pair,target=pair>>8;
    return source==PLANE_PALETTE_SLOT ? PLANE_SLOT_TO_BG[target] : PLANE_BG_TO_SLOT[source];
}
void remap_plane_background(uint8_t source) BANKED {
    uint8_t code;
    if (source&128) {
        uint8_t profile=G.light+(view_mode==VIEW_DITHERED ? 21 : 0);
        code=plane_fixed_codes[profile][(source&7)==PLANE_PALETTE_SLOT ?
            ((source&15)==9 ? 10 : (source&7)==6 ? 11 : 9) :
            (source&15)==9 ? 8 : source&7];
    } else code=PLANE_BG_TO_SLOT[source&7];
    if (code!=0xe4) remap_flat_pixels((uint8_t *)0xbf80u,code);
}
/* An unchanged ink index can merge a retained wall into a new floor when
   the tile acquires another palette. Certify only actual retained texels:
   exact RGB555 is safe; approximation must stay distinct from both plane
   colors. Source bit7 selects the fixed shader. */
uint8_t plane_background_compatible(uint16_t valid,uint8_t source) BANKED {
    uint8_t safe;
    if (source&128) {
        uint8_t profile=G.light+(view_mode==VIEW_DITHERED ? 21 : 0);
        safe=plane_palette_contrast[profile][(source&7)==PLANE_PALETTE_SLOT ?
            ((source&15)==9 ? 18 : (source&7)==6 ? 19 : 17) :
            (source&15)==9 ? 16 : 8+(source&7)];
    } else safe=PLANE_RETAINED_SAFE[source&7];
    if (safe==15) return 1;
    for (uint8_t row=0;row<8;++row) {
        uint8_t keep=((valid&1) ? 0 : 240)|((valid&256) ? 0 : 15);
        valid>>=1;
        if (!keep) continue;
        uint8_t low=((uint8_t *)0xbf80u)[row*2],high=((uint8_t *)0xbf80u)[row*2+1];
        for (uint8_t ink=0;ink<4;++ink)
            if (!(safe&(1u<<ink)) &&
                ((ink&1 ? low : (uint8_t)~low)&
                 (ink&2 ? high : (uint8_t)~high)&keep)) return 0;
    }
    return 1;
}
static void upload_palette(uint8_t slot,const uint8_t *colors) {
    BCPS_REG=128u+slot*8u;
    for (uint8_t i=0;i<8;++i) {
        uint8_t value=colors[i];
        while(STAT_REG&2) {}
        BCPD_REG=value;
    }
}
/* Restore the retiring page's lease, then install the incoming page's exact
   payload. Palette ownership changes atomically with its tile-map page. */
void present_plane_palette(uint8_t buffer) BANKED {
    uint8_t previous=SVBK_REG;
    SVBK_REG=buffer;
    uint8_t new_slot=PLANE_PALETTE_SLOT;
    if (G.front_buffer) {
        SVBK_REG=G.front_buffer;
        uint8_t old_slot=PLANE_PALETTE_SLOT;
        if (old_slot<8 && old_slot!=new_slot) {
            uint8_t colors[8];
            read_palette(old_slot,0,colors);
            upload_palette(old_slot,colors);
        }
    }
    SVBK_REG=buffer;
    if (new_slot<8) upload_palette(new_slot,PLANE_PALETTE_COLORS);
    SVBK_REG=previous;
}
/* A lighting change prepares the next page while the old page is visible.
   Its leased colors must survive the ordinary 64-byte base-ramp upload. */
void preserve_front_plane_palette(uint8_t *colors) BANKED {
    uint8_t previous=SVBK_REG;
    if (G.front_buffer) {
        SVBK_REG=G.front_buffer;
        if (PLANE_PALETTE_SLOT<8)
            memcpy(colors+PLANE_PALETTE_SLOT*8u,PLANE_PALETTE_COLORS,8);
    }
    SVBK_REG=previous;
}
