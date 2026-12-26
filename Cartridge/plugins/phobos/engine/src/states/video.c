#pragma bank 255
#include "billboard.h"
#include "actor_scale_y.inc"
#include "plane_palette.h"
#include "masked_view.h"
#include "flat_faces.h"
#include "font.inc"
#include "close_actor.h"
void map_marker(void) BANKED;
void stationary_background(void) BANKED;
#include "status_panel.inc"
#include "plane_flat_tiles.h"
#include "object_dma.h"
static void off(void) {
    G.pending_buffer = 0;
    if (LCDC_REG & 128) {
        frame_wait();
        LCDC_REG = 0;
    }
}
void load_view_art(void) BANKED {
    load_sky_lookup();
    SVBK_REG = 5; /* Preserve the former table-loader bank contract. */
    VBK_REG = 0;
    copy_rom(&G.performance_atlas, 0, (void *)0x9000, 128u * 16);
    copy_rom(&G.performance_atlas, 128u*16, (void *)0x8800, 32u*16);
    copy_rom(&G.wall_edges, 0, (void *)0x8a00, 96u*16);
    VBK_REG = 1;
    copy_rom(&G.performance_flats, 0, (void *)0x9000, 128u * 16);
    copy_rom(&G.performance_flats, 128u*16, (void *)0x8800, 16u*16);
    copy_rom(&G.deck_extra, 0, (void *)0x9600u, 23u * 16);
    copy_rom(&G.deck_extra, 23u * 16, (void *)0x8e00u, 32u * 16);
    if (view_mode) {
        load_flat_steps();
        if (!geometry_only) load_static_plane();
    }
    VBK_REG = 0;
}
static void palettes(const uint8_t *p, uint8_t obj) {
    uint8_t i;
    if (obj) {
        OCPS_REG = 128;
        for (i = 0; i < 64; ++i)
            OCPD_REG = *p++;
    } else {
        BCPS_REG = 128;
        for (i = 0; i < 64; ++i)
            BCPD_REG = *p++;
    }
}
static void tiles(const Rom *r, uint16_t off, uint16_t addr, uint16_t n) {
    copy_rom(r, off, (void *)addr, n);
}
void video_screen(Rom *r) BANKED {
    uint16_t i;
    uint8_t *dst;
    off();
    VBK_REG = 0;
    SCX_REG = 0;
    SCY_REG = 0;
    WX_REG = 167;
    WY_REG = 144;
    SWITCH_RAM(0);
    copy_rom(r, 0, TMP, 64);
    palettes(TMP, 0);
    SVBK_REG = 5;
    for (i = 0; i < 360; ++i) {
        dst = (uint8_t *)0x9800 + (i / 20) * 32 + i % 20;
        *dst = i % 180;
    }
    if (G.mode == MAP) {
        uint16_t *pattern = (uint16_t *)0xd200u;
        copy_rom(r, 424, pattern, 720);
        for (i=0; i<360; ++i) {
            VBK_REG = i >= 180;
            copy_rom(r, 1144u + pattern[i]*16u, (void *)(0x8000u + (i%180)*16u), 16);
        }
        VBK_REG = 0;
    } else tiles(r, 424, 0x8000, 2880);
    memcpy((void *)0x8b40, doom_font, sizeof(doom_font));
    VBK_REG = 1;
    copy_rom(r, 64, (void *)0xd000, 360);
    for (i = 0; i < 360; ++i)
        *((uint8_t *)0x9800 + (i / 20) * 32 + i % 20) = ((uint8_t *)0xd000)[i] | (i >= 180 ? 8 : 0);
    if (G.mode != MAP) tiles(r, 3304, 0x8000, 2880);
    VBK_REG = 0;
    if (G.mode == MAP) {
        map_marker();
        LCDC_REG = 0x97;  /* enable 8x16 sprites with the completed map */
    } else {
        LCDC_REG = 0x91;
    }
}
/* The gray world ramp is 2 in Fast Play, 0 in other views. The face,
   red digits and colored keycards have independent, stable palette IDs. */
static uint8_t steel_ink(void) {
    return CACHED_VIEW(view_mode) && !geometry_only ? 10 : 8;
}
static void load_status_panel(void) {
    uint8_t steel=steel_ink();
    VBK_REG=1;
    /* The plane renderer can use any of its 26 shared slots immediately.
       The generated table omits them even behind the portrait. */
    for (uint8_t i=0;i<sizeof(plate_tiles);++i)
        memcpy((void *)(0x8000u+16u*plate_tiles[i]),plate_patterns[i],16);
    for (uint8_t page=0;page<2;++page) {
        uint8_t *dst=(uint8_t *)(page ? 0x9dc0 : 0x99c0);
        for (uint8_t row=0;row<4;++row,dst+=32) {
            VBK_REG=0;
            memcpy(dst,plate_map+row*20u,20);
            VBK_REG=1;
            for (uint8_t x=0;x<20;++x) {
                uint8_t ink=plate_ink[row*20u+x];
                /* The red and the steel both convert to gray level 11.
                   Use the bright steel ink for monochrome counters. */
                if (ink==4 && view_mode==VIEW_DITHERED) ink=0;
                dst[x]=ink ? (ink|8) : steel;
            }
        }
    }
}
void video_game(void) BANKED {
    off();
    SCX_REG = SCY_REG = 0;
    SWITCH_RAM(0);
    copy_rom(&G.images[3], 0, TMP, 128);
    if (view_mode == VIEW_DITHERED) grayscale_palette(TMP, 64);
    palettes(TMP, 0);
    palettes(TMP + 64, 1);
    load_status_panel();
    G.can_spare_palette=1;
    SVBK_REG=5;
    load_sprite_directory();
    VBK_REG=0;
    reset_billboard_tiles();
    G.pg = 0;
    G.gun_cache = 255;
    SMALL_FRONT = SMALL_NEXT = 0;
    memset((void *)0xda90u, 0, 100);
    memset(SMALL_CROPS, 0, 40);
    /* WRAM5 D700..D77F is the Fast Play descriptor table. */
    memset((void *)0xd700u,255,128);
    G.last_object_count = 0;
    *(uint8_t *)0xda85 = *(uint8_t *)0xda86 = 255;
    memset(G.object_cache, 255, 3);
    G.hudhp = 255;
    G.face_cache = 255;
    memset(OAM_BUF, 0, 160);
    memset((void *)0xfe00, 0, 160);
    /* Both pages are populated before enabling the next frame. */
    G.light = 255;
    video_light();
    prepare_performance();
    SVBK_REG = 5;
    for (uint16_t i=9; i<256; ++i)
        ((uint8_t *)0xd800)[i] = i<29 ? 208 : 56 + ((41u * actor_scale_y[i]) >> 8);
    if (geometry_only) {
        geometry_tiles();
        draw_performance();
        video_hud();
        geometry_present();
        return;
    }
    draw_performance();
    video_hud();
    video_objects(1);
    video_present();
}
static void map_dma(uint8_t source, uint8_t dest) {
    HDMA1_REG = source; HDMA2_REG = 0;
    HDMA3_REG = dest; HDMA4_REG = 0;
    HDMA5_REG = 27;
}
/* During a scheduled VBlank the two maps take 56 DMA blocks. Reserve
   room for OAM and register writes, then issue only the pending OBJ transfers.
   The software OAM and its matching tiles become visible together. */
static void upload_frame_objects(uint8_t *counts) NAKED {
    counts;
    __asm
        ld h,d
        ld l,e
        ld a,#1
        ldh (#0x70),a
        xor a
        ldh (#0x4f),a
        ldh (#0x52),a
        ld a,(hl)
        or a
        jr z,47700$
        dec a
        ld b,a
        ld (hl),#0
        ld a,#208
        ldh (#0x51),a
        ld a,(#0xc0a0)
        swap a
        and #15
        ldh (#0x53),a
        xor a
        ldh (#0x54),a
        ld a,b
        ldh (#0x55),a
47700$:
        inc hl
        ld a,(hl)
        or a
        jr z,47701$
        dec a
        ld b,a
        ld (hl),#0
        ld a,#212
        ldh (#0x51),a
        xor a
        ldh (#0x52),a
        ld a,#5
        ldh (#0x53),a
        ld a,#128
        ldh (#0x54),a
        ld a,b
        ldh (#0x55),a
47701$:
        inc hl
        ld a,(hl)
        or a
        jr z,47702$
        dec a
        ld b,a
        ld (hl),#0
        ld a,#216
        ldh (#0x51),a
        xor a
        ldh (#0x52),a
        ld a,#1
        ldh (#0x4f),a
        xor a
        ldh (#0x53),a
        ldh (#0x54),a
        ld a,b
        ldh (#0x55),a
47702$:
        inc hl
        ld a,(hl)
        or a
        jr z,47703$
        dec a
        ld b,a
        ld (hl),#0
        ld a,#220
        ldh (#0x51),a
        xor a
        ldh (#0x52),a
        ld a,#1
        ldh (#0x4f),a
        ld a,#3
        ldh (#0x53),a
        ld a,#0
        ldh (#0x54),a
        ld a,b
        ldh (#0x55),a
47703$:
        xor a
        ldh (#0x4f),a
        ret
    __endasm;
}
/* The four HUD cells behind each row of the marine portrait never appear
   on either map. Each render buffer owns two groups of four of those IDs. */
static void upload_details(uint8_t count, uint8_t buffer, uint8_t hblank) {
    uint16_t dest = buffer == 2 ? 0x8980 : 0x8c00;
    VBK_REG = 1;
    for (uint8_t i=0; i<count; i+=4, dest+=320) {
        uint8_t blocks = count-i;
        if (blocks>4) blocks=4;
        if (hblank) dma(DETAIL_TILES+16*i, dest, blocks);
        else {
            HDMA1_REG=0xd4; HDMA2_REG=i<<4;
            HDMA3_REG=(dest>>8)&31; HDMA4_REG=(uint8_t)dest;
            HDMA5_REG=blocks-1;
        }
    }
}
static void present_palette(uint8_t buffer) {
    if (view_mode==VIEW_SHARED) present_shared_light(buffer);
    else present_plane_palette(buffer);
    if(G.palette_live==G.palette_next && G.sprite_back_live==G.sprite_back_next) return;
    BCPS_REG=0xb0u;
    for(uint8_t i=0;i<8;++i) {
        uint8_t value=G.overlay_colors[i];
        while(STAT_REG&2) {}
        BCPD_REG=value;
    }
    G.palette_live=G.palette_next;
    G.sprite_back_live=G.sprite_back_next;
}
void video_present(void) BANKED {
    uint16_t addr;
    G.pg ^= 1;
    addr = G.pg ? 0x9c00 : 0x9800;
    SVBK_REG = G.pending_buffer ? G.pending_buffer : G.performance_buffer;
    uint8_t buffer = SVBK_REG & 7;
    uint8_t details = DETAIL_COUNT;
    G.pending_buffer = 0;
    uint8_t pending = G.sprite_tiles[0]+G.sprite_tiles[1]+G.sprite_tiles[2]+G.sprite_tiles[3];
    *(uint8_t *)0xc0a0 = G.gun_dest;
    uint8_t budget = pending + details + (details ? 6 : 0);
    if (budget <= 52) {
        uint8_t ly = LY_REG;
        /* The map and OBJ buffers are complete. Spend only the early
           part of the display wait preparing immutable directory rows. */
        if (ly<85 && G.walk && CACHED_VIEW(view_mode)) {
            prefetch_window();
            ly = LY_REG;
        }
        /* The maps take four scanlines at double speed. Reserve the
           remaining VBlank time for changed object tiles and OAM DMA. */
        if ((LCDC_REG & 128) && !(ly == 144 || (ly == 145 && budget <= 16) ||
                                  (ly == 146 && budget <= 8) || (ly == 147 && !budget))) frame_wait();
        if (details) upload_details(details, buffer, 0);
        VBK_REG = 0; map_dma(0xd0, G.pg ? 0x1c : 0x18);
        VBK_REG = 1; map_dma(0xd2, G.pg ? 0x1c : 0x18);
        if (pending) upload_frame_objects(G.sprite_tiles);
        else VBK_REG = 0;
        _shadow_OAM_base = 0xc0;
        __critical { refresh_OAM(); }
        present_palette(buffer);
        LCDC_REG = G.pg ? 0x8f : 0x87;
        G.front_buffer=buffer;
        if(G.bg_pending) retire_billboard_tiles();
        poll_controls();
        SVBK_REG = 5;
        SMALL_FRONT = SMALL_NEXT;
        return;
    } else {
        if (details) upload_details(details, buffer, 1);
        VBK_REG = 0; dma(PERF_TILES, addr, 28);
        VBK_REG = 1; dma(PERF_ATTR, addr, 28);
    }
    VBK_REG = 0;
    poll_controls();
    video_commit_objects();
    present_palette(buffer);
    LCDC_REG = G.pg ? 0x8f : 0x87;
    G.front_buffer=buffer;
    if(G.bg_pending) retire_billboard_tiles();
}
/* In WRAM 5, reuse the former HUD attribute cache. Neither the face
   uploader (D000..D0FF) nor the sprite directory touches these bytes. */
#define HUD_OWNED (HUD_BUF[1408])
#define HUD_AMMO_HIGH (HUD_BUF[1409])
static void number(uint8_t column,uint16_t value) {
    uint8_t digits[3]={10,10,10};
    /* Neither a fist nor a saw has an ammunition counter. */
    if (value!=65535u) {
        uint8_t hundreds=0;
        while (value>=100) { value-=100; ++hundreds; }
        if (hundreds) digits[0]=hundreds;
        uint8_t tens=(uint8_t)value/10;
        if (tens || hundreds) digits[1]=tens;
        digits[2]=(uint8_t)value-10*tens;
    }
    VBK_REG=0;
    /* A narrower leading digit leaves a divider ahead of both percentages. */
    for (uint8_t i=0;i<3;++i) {
        const uint8_t *pair=plate_digits[digits[i]];
        if (!i && column) pair=plate_caps[digits[0]<=2 ? digits[0] : 0];
        uint8_t *dst=(uint8_t *)0x99c0+column+i;
        uint8_t top=pair[0],bottom=pair[1];
        while (STAT_REG&2) {}
        dst[0]=top;
        while (STAT_REG&2) {}
        dst[32]=bottom;
        while (STAT_REG&2) {}
        dst[1024]=top;
        while (STAT_REG&2) {}
        dst[1056]=bottom;
    }
    VBK_REG=1;
}
static void hud_keys(uint8_t value) {
    static const uint8_t colors[]={3,7,4};
    /* Material matching leaves ink 3 of the blue ramp unused. The
       background keeps the atlas colors until the blue key is held. */
    if (view_mode==VIEW_SHARED && (value&1)) {
        BCPS_REG=128u+3u*8u+6u;
        while (STAT_REG&2) {}
        BCPD_REG=(uint8_t)RGB(10,13,23);
        while (STAT_REG&2) {}
        BCPD_REG=RGB(10,13,23)>>8;
    }
    uint8_t steel=steel_ink();
    for (uint8_t page=0;page<2;++page) {
        uint8_t *dst=(uint8_t *)(page ? 0x9dd2 : 0x99d2);
        for (uint8_t i=0;i<3;++i,dst+=32) {
            uint8_t owned=(value>>i)&1;
            uint8_t attr=owned ? (8|colors[i]) : steel;
            uint8_t right_attr=owned ? attr : (attr|32); /* mirror the empty socket */
            uint8_t left=key_slots[owned][0],right=key_slots[owned][1];
            VBK_REG=0;
            while (STAT_REG&2) {}
            dst[0]=left; dst[1]=right;
            VBK_REG=1;
            while (STAT_REG&2) {}
            dst[0]=attr;
            while (STAT_REG&2) {}
            dst[1]=right_attr;
        }
    }
}
static void hud_arms(uint8_t hint, uint8_t first) {
    uint8_t steel=steel_ink();
    if (!first && hint && hint==G.hud_prompt) return;
    memcpy(HUD_BUF,hint ? use_panels[hint-1] : arms_panel,144);
    if (!hint) {
        for (uint8_t i=0;i<6;++i) if (G.owned&(1u<<i)) {
            uint8_t *tile=HUD_BUF+48+16*i;
            for (uint8_t y=1;y<=5;++y) tile[2*y]|=tile[2*y+1];
        }
    }
    VBK_REG=1;
    dma(HUD_BUF,HUD_ARMS_ADDR,9);
    /* Restore current ownership after a prompt, even when a weapon
       was picked up while the prompt was visible. */
    for (uint8_t page=0;page<2;++page) {
        uint8_t *row=(uint8_t *)(page ? 0x9dc7 : 0x99c7);
        uint8_t flags=G.owned;
        for (uint8_t y=0;y<3;++y,row+=32) {
            for (uint8_t x=0;x<3;++x) {
                uint8_t ink=hint || (y && (flags&1)) ? 15 : steel;
                if (y) flags>>=1;
                while (STAT_REG&2) {}
                row[x]=ink;
            }
        }
    }
}
static void hud_face(uint8_t band,uint8_t look) {
    copy_rom(&G.faces[band],(uint16_t)look<<8,HUD_BUF,256);
    /* Inset the streamed face behind a continuous dark and bronze rim. */
    for (uint8_t i=0;i<4;++i) {
        uint8_t *edge=HUD_BUF+64*i;
        for (uint8_t j=0;j<16;j+=2) {
            edge[j]=(edge[j]&0x3f)|0x40;
            edge[j+1]&=0x3f;
            edge[j+48]=(edge[j+48]&0xfc)|2;
            edge[j+49]&=0xfc;
        }
        edge=HUD_BUF+16*i;
        edge[0]=edge[1]=edge[3]=0; edge[2]=255;
        edge[204]=255; edge[205]=edge[206]=edge[207]=0;
    }
    dma(HUD_BUF,0x9200,16);
}
void video_hud(void) BANKED {
    uint16_t ammo = (!G.weapon || G.weapon==5) ? 65535u :
                    G.weapon==2 ? G.ammo[1] : G.weapon==4 ? G.ammo[2] :
                    (uint16_t)G.ammo[0]+BULLET_RESERVE;
    uint8_t health_band = G.hp > 80 ? 0 : G.hp > 60 ? 1 : G.hp > 40 ? 2 : G.hp > 20 ? 3 : 4;
    uint8_t face;
    SVBK_REG = 5;
    if (G.face_cache == 255 || *(uint16_t *)0xda82 != (G.ticks >> 5)) {
        *(uint16_t *)0xda82 = G.ticks >> 5;
        static const uint8_t glances[4] = {0, 1, 0, 2};
        *(uint8_t *)0xda84 = glances[(G.ticks >> 5) & 3];
    }
    face = health_band * 3 + *(uint8_t *)0xda84;
    uint8_t first = G.face_cache == 255;
    uint8_t ammo_changed=first || G.hudammo!=(uint8_t)ammo || HUD_AMMO_HIGH!=(ammo>>8);
    uint8_t arms_changed=first || G.hud_prompt!=G.prompt || HUD_OWNED!=G.owned;
    if (!arms_changed && G.face_cache == face && !ammo_changed && G.hudhp == G.hp
        && G.hudarmor == G.armor && G.hudkeys == G.keys) return;
    VBK_REG = 1;
    if (ammo_changed) number(0, ammo);
    if (first || G.hudhp != G.hp) number(3, G.hp);
    if (first || G.hudarmor != G.armor) number(14, G.armor);
    if (first || G.hudkeys != G.keys) hud_keys(G.keys);
    if (arms_changed) hud_arms(G.prompt,first);
    HUD_OWNED=G.owned;
    HUD_AMMO_HIGH=ammo>>8;
    if (G.face_cache != face) hud_face(health_band, *(uint8_t *)0xda84);
    G.hudhp = G.hp; G.hudarmor = G.armor; G.hudammo = ammo;
    G.hudkeys = G.keys; G.face_cache = face;
    G.hud_prompt = G.prompt;
    VBK_REG = 0;
}
/* Each strip is one 8x16 hardware object. Reserve independent VRAM slots so
   changing the marine's weapon cannot evict a monster mid-frame. */
/* The old OAM still references the previous pose while the world is drawn.
   Upload new tiles and their matching OAM together in vertical blank. */
void video_commit_objects(void) BANKED {
    uint8_t pending = G.sprite_tiles[0] + G.sprite_tiles[1] + G.sprite_tiles[2] + G.sprite_tiles[3];
    uint8_t lcd_on = LCDC_REG & 128;
    /* The gun uses at most 36 tiles, the two close actors 30 each. If a
       fourth changed pose pushes the batch over 96, stream that far actor
       during the sprite-free HUD scanlines. Its small pose fits in 20 HBlanks. */
    if (lcd_on && pending > 96) {
        uint8_t count = G.sprite_tiles[3];
        while (LY_REG != 112) {}
        SVBK_REG = 1;
        VBK_REG = 1;
        uint8_t early=count>30?30:count;
        dma((void *)0xdc00u, 0x8300u, early);
        if (early==count) { G.sprite_tiles[3]=0; pending-=count; }
        else {
            /* The remaining pairs fit alongside the other slots in VBlank. */
            frame_wait();
            HDMA1_REG=0xdd; HDMA2_REG=0xe0; HDMA3_REG=4; HDMA4_REG=0xe0;
            HDMA5_REG=count-early-1;
            G.sprite_tiles[3]=0; pending-=count;
        }
    }
    if (lcd_on) {
        uint8_t ly = LY_REG;
        if (ly != 144 && !(ly >= 145 && ly <= 149 && pending <= 16))
            frame_wait();
    }
    *(uint8_t *)0xc0a0 = G.gun_dest;
    upload_frame_objects(G.sprite_tiles);
    _shadow_OAM_base = 0xc0;
    __critical { refresh_OAM(); }
    SVBK_REG = 5;
    SMALL_FRONT = SMALL_NEXT;
}
void video_light(void) BANKED {
    /* Geometry has its own ramp after the five textured lighting profiles. */
    uint8_t ramp = view_mode ? 20 : SECT[G.zone].light_ramp & SECTOR_LIGHT_RAMP_MASK;
    if (LIGHT_GOGGLES && !view_mode) ramp |= 3;
    if (ramp == G.light)
        return;
    G.light = ramp;
    SWITCH_RAM(0);
    uint8_t *colors = (uint8_t *)0xc0c0u; /* Ray scratch is idle between views. */
    copy_rom(&G.images[3], 128u + ((uint16_t)ramp << 6), colors, 64);
    if (G.palette_live != 255) {
        copy_rom(&G.images[3],64u+G.palette_live*8u,colors+48,8);
        if (G.sprite_back_live != 255 && view_mode)
            copy_rom(&G.images[3], 128u + ((uint16_t)ramp << 6) + G.sprite_back_live * 2u, colors+48, 2);
        else { colors[48]=0x63; colors[49]=0x0c; }
    }
    /* A byte checked in HBlank also has the following OAM scan available. */
    if (view_mode == VIEW_DITHERED) grayscale_palette(colors, 32);
    preserve_front_plane_palette(colors);
    BCPS_REG = 128;
    for (uint8_t i = 0; i < 64; ++i) {
        uint8_t color = colors[i];
        while (STAT_REG & 2) {}
        BCPD_REG = color;
    }
}
