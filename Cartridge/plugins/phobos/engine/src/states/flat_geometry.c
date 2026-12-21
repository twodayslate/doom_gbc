#pragma bank 255
#include "doom.h"
#include "flat_steps.inc"
#include "flat_rails.inc"
#include "flat_walls.inc"
#include "flat_landmarks.inc"
#define FLAT_FACE_FIELDS
#define FLAT_FACE_LISTS
#include "flat_faces.h"
#include "ceiling_regions.h"

void reset_flat_faces(void) BANKED {
    SWITCH_RAM(1);
    memset(FLAT_FACE_HEADS,FLAT_FACE_NONE,60);
    FLAT_FACE_COUNT=0;
    FLAT_FACE_PAGE=SVBK_REG&7;
    FLAT_FACE_WRITER[0]=FLAT_FACE_NONE;
    memset(FEATURE_CEILING_BOUNDS,0,43);
    FEATURE_CEILING_HEIGHT=0;
    FEATURE_CEILING_STATE=SVBK_REG&7;
    FEATURE_CEILING_SEEN=0;
    SWITCH_RAM(0);
    FLAT_FACE_PENDING=0;
    for (uint8_t row=0; row<4; ++row)
        memset((void *)(0xd036u + 32u*row), FLAT_FACE_EMPTY, 10);
}

/* The painter can offer a nearer portal face after a distant partial tile.
   Identical wall shades are not an occlusion test. Clip the retained pixel
   interval against every nearer wall before that wall's material is drawn. */
void clip_flat_face_span(uint16_t span) BANKED {
    if (*(uint8_t *)0xce05) return;
    flush_flat_face_writer(0);
    if (!(FLAT_FACE_PENDING&128)) return;
    uint8_t top=span, bottom=span>>8;
    if (top>=bottom) return;
    uint8_t col=*(uint8_t *)0xffa8, depth=*(uint8_t *)0xce03;
    SWITCH_RAM(1);
    FLAT_FACE_WRITER[0]=top;FLAT_FACE_WRITER[1]=bottom;
    FLAT_FACE_WRITER[2]=col;FLAT_FACE_WRITER[3]=POST_WIDTH;
    FLAT_FACE_WRITER[4]=depth;
    SWITCH_RAM(0);
    for (uint8_t x=col; x<20 && x<col+POST_WIDTH; ++x) {
        for (uint8_t slot=flat_face_first(x,0);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,0)) {
            uint8_t row=*flat_face_field(slot,0);
            if (row==255 || (row&FLAT_FACE_CONFLICT) || depth>=*flat_face_field(slot,5)) continue;
            uint8_t shape=*flat_face_field(slot,1), y=(row&15)*8;
            uint8_t lo=y+(shape&7), hi=y+((shape>>3)&7)+1;
            if (top>=hi || bottom<=lo) continue;
            if ((top<=lo && bottom>=hi) || (top>lo && bottom<hi)) {
                /* No interval, or two disjoint intervals, remain. Preserve
                   the ordinary coarse result instead of exposing a face. */
                *flat_face_field(slot,0)=row|FLAT_FACE_CONFLICT;
            } else {
                if (top<=lo) lo=bottom;
                else hi=top;
                *flat_face_field(slot,1)=(shape&FLAT_FACE_COARSE)|(lo&7)|(((hi-1)&7)<<3);
                /* Preserve the later wall's actual pixels outside the kept
                   interval; restoring the earlier background would erase it. */
                *flat_face_field(slot,0)=row|FLAT_FACE_CURRENT_BG;
            }
        }
    }
}

/* A tile ID can describe both an old saved background and a newly refined
   floor. Test actual horizontal-plane depth rather than that fingerprint.
   VALID/DRY/RISER are the current fine column's two four-pixel masks. */
void clip_flat_faces_to_planes(uint8_t col,uint16_t high_scale) BANKED {
    if (!(FLAT_FACE_PENDING&128)) return;
    uint16_t low_scale=*(uint16_t *)0xafc8u;
    uint8_t low_in_range=*(uint16_t *)0xafcau==0;
    for (uint8_t slot=flat_face_first(col,3);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
        uint8_t record=*flat_face_field(slot,0);
        if (record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT)) continue;
        uint8_t row=record&15;
        if (row<7 || row>=14) continue;
        uint8_t shape=*flat_face_field(slot,1),lo=shape&7,hi=((shape>>3)&7)+1;
        /* Dispatch has actually written these horizontal pixels. When both
           halves cover every pixel outside this exact face, the live cell
           is a complete background even if palette remapping changed its
           fingerprint. This grants no horizontal depth/occlusion authority. */
        uint8_t span=(1u<<hi)-(1u<<lo),at=row-7;
        if (((((uint8_t *)0xaec0u)[at]&~((uint8_t *)0xae90u)[at])|span)==255 &&
            (((((uint8_t *)0xaec0u)[at+8]&~((uint8_t *)0xae90u)[at+8])|span)==255)) {
            record|=FLAT_FACE_CURRENT_BG;
            *flat_face_field(slot,0)=record;
        }
        uint8_t bin=*flat_face_field(slot,5);
        /* Source inverse-depth lookup truncation can move the stored bin
           past the true face. Bound that error before claiming a floor is
           nearer; direct/native depths receive the same conservative test. */
        uint8_t uncertainty=1+(((uint16_t)bin*bin)>>13);
        uint16_t depth=bin>uncertainty ? (uint16_t)(bin-uncertainty)*4u : 0;
        if (!depth) continue;
        /* Fine rows start at56. The opaque minimum's extra row of coverage
           is not evidence that a horizontal point is in front of a face. */
        uint16_t sample=(uint16_t)(row*8u+lo-56u)*depth;
        for (uint8_t y=lo;y<hi;++y,sample+=depth) {
            uint8_t bit=1u<<y;
            for (uint8_t half=0;half<2;++half) {
                uint8_t at=row-7+half*8;
                if (!(((uint8_t *)0xaec0u)[at]&bit) ||
                    (((uint8_t *)0xae90u)[at]&bit)) continue;
                uint8_t dry=((uint8_t *)0xae80u)[at]&bit;
                if (dry ? sample>high_scale : low_in_range && sample>low_scale) {
                    FLAT_FACE_FLOOR_MASKS[slot*2+half]|=bit;
                    *flat_face_field(slot,0)=record|FLAT_FACE_CURRENT_BG;
                }
            }
        }
    }
}

/* Reuse only flat commands whose ordinary shade is already present. The
   current pixels and acknowledged writer lineage are both required: a
   saved-only sub-tile command may be the face's only visible representation.
   Textured commands can protect an inward-rounded boundary and never donate. */
/* Reservation keeps SRAM1 mapped after its one page check. Its ordered
   links need no bank switch or repeated owner check inside every scan. */
static uint8_t reserved_next(uint8_t slot) NAKED PRESERVES_REGS(b,c,d) {
    slot;
    __asm
        ld e,a
        add #0xa4
        ld l,a
        ld h,#0xa0
        ld a,(hl)
        cp e
        jr c,53400$
        ret nz
53400$:
        ld a,#255
        ret
    __endasm;
}

static uint8_t reserve_flat_face(uint8_t receiver,uint8_t depth,uint8_t receiving) {
    if (!(view_mode&1) || receiver>=20) return 0;
    SWITCH_RAM(1);
    if (FLAT_FACE_PAGE!=(SVBK_REG&7) || (FLAT_FACE_COUNT&63)!=FLAT_FACE_SLOTS) {
        SWITCH_RAM(0);
        return 0;
    }
    uint8_t victim=FLAT_FACE_NONE, dead=0;
    for (uint8_t col=0;col<20;++col) {
        uint8_t count=0;
        for (uint8_t slot=FLAT_FACE_HEADS[col];slot<FLAT_FACE_SLOTS;
             slot=reserved_next(slot)) {
            uint8_t record=*flat_face_field(slot,0);
            if (record==FLAT_FACE_EMPTY || (record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED))) dead=1;
            else ++count;
        }
        /* Any dead command makes donation irrelevant: the original policy
           compacts dead slots and discards every candidate victim. */
        if (dead || ((receiving<2) ? count<=2 : col!=receiver)) continue;
        for (uint8_t slot=FLAT_FACE_HEADS[col];slot<FLAT_FACE_SLOTS;
             slot=reserved_next(slot)) {
            uint8_t *fields=flat_face_field(slot,0);
            uint8_t record=*fields;
            if (record==FLAT_FACE_EMPTY || (record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED))) continue;
            if (!(fields[0x80]&FLAT_FACE_COARSE)) continue;
            uint8_t style=fields[0x100]&127;
            uint16_t cell=(uint16_t)(record&15)*32u+col;
            if (PERF_TILES[cell]!=DEPTH_TILE_BASE+(style>>3) ||
                PERF_ATTR[cell]!=(style&7) ||
                (receiving>=2 && depth>=fields[0x300]) ||
                (victim!=FLAT_FACE_NONE &&
                 (fields[0x300]<*flat_face_field(victim,5) ||
                  (fields[0x300]==*flat_face_field(victim,5) && slot<victim)))) continue;
            uint8_t proven=1;
            for (uint8_t other=FLAT_FACE_HEADS[col];other<FLAT_FACE_SLOTS;
                 other=reserved_next(other)) {
                uint8_t *other_fields=flat_face_field(other,0);
                uint8_t prior=*other_fields;
                if ((prior&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED|FLAT_FACE_CURRENT_BG)) ||
                    (prior&15)!=(record&15)) continue;
                if (other_fields[0x200]!=fields[0x200] ||
                    other_fields[0x280]!=fields[0x280]) { proven=0;break; }
            }
            if (proven) victim=slot;
        }
    }
    if (!dead && victim==FLAT_FACE_NONE) { SWITCH_RAM(0);return 0; }
    /* Dead commands need no live donation. An explicitly proved coarse
       victim remains visible as the current background of its survivors. */
    if (dead) victim=FLAT_FACE_NONE;
    if (victim!=FLAT_FACE_NONE) {
        uint8_t record=*flat_face_field(victim,0);
        for (uint8_t col=0;col<20;++col) {
            uint8_t found=0;
            for (uint8_t slot=FLAT_FACE_HEADS[col];slot<FLAT_FACE_SLOTS;
                 slot=reserved_next(slot)) if (slot==victim) found=1;
            if (!found) continue;
            for (uint8_t slot=FLAT_FACE_HEADS[col];slot<FLAT_FACE_SLOTS;
                 slot=reserved_next(slot)) {
                uint8_t prior=*flat_face_field(slot,0);
                if (!(prior&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED)) &&
                    (prior&15)==(record&15)) *flat_face_field(slot,0)=prior|FLAT_FACE_CURRENT_BG;
            }
            break;
        }
    }
    uint8_t old_count=FLAT_FACE_COUNT, pending=FLAT_FACE_PENDING&128, used=0;
    /* Temporarily replace every old next link by its owning column. Read
       each link before overwriting it; all lists are monotonically ordered. */
    for (uint8_t col=0;col<20;++col) {
        uint8_t slot=FLAT_FACE_HEADS[col];
        FLAT_FACE_HEADS[col]=FLAT_FACE_NONE;
        while (slot<FLAT_FACE_SLOTS) {
            uint8_t next=FLAT_FACE_LINKS[slot];
            FLAT_FACE_LINKS[slot]=col;
            slot=next;
        }
    }
    for (uint8_t old=0;old<(old_count&63);++old) {
        /* Read the old tag before LINKS[used] may replace this byte. */
        uint8_t *source=flat_face_field(old,0);
        uint8_t col=FLAT_FACE_LINKS[old], record=*source;
        if (old==victim || record==FLAT_FACE_EMPTY ||
            (record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED))) continue;
        uint8_t *dest=flat_face_field(used,0);
        if (used!=old) {
            *dest=*source;
            dest[0x80]=source[0x80];dest[0x100]=source[0x100];
            dest[0x200]=source[0x200];dest[0x280]=source[0x280];
            dest[0x300]=source[0x300];
        }
        dest[0x100]=(dest[0x100]&127)|(used ? 0 : pending);
        /* Keep the owner tag until every source record has moved. */
        FLAT_FACE_LINKS[used]=col;
        ++used;
    }
    /* Reverse prepending recreates the same ascending links in linear time,
       without a per-column tail array or repeatedly walking old prefixes. */
    for (uint8_t slot=used;slot;) {
        --slot;
        uint8_t col=FLAT_FACE_LINKS[slot];
        FLAT_FACE_LINKS[slot]=FLAT_FACE_HEADS[col];
        FLAT_FACE_HEADS[col]=slot;
    }
    for (uint8_t slot=used;slot<FLAT_FACE_SLOTS;++slot) {
        *flat_face_field(slot,0)=FLAT_FACE_EMPTY;
        FLAT_FACE_LINKS[slot]=FLAT_FACE_NONE;
    }
    FLAT_FACE_COUNT=(old_count&128)|(victim==FLAT_FACE_NONE ? 0 : 128)|used;
    if (!used) FLAT_FACE_PENDING&=127;
    SWITCH_RAM(0);
    return used<FLAT_FACE_SLOTS;
}

/* The fast flat-wall fill rounds to complete tile rows. Retain its two
   partial boundary tiles before that fill, then refine them after the ray
   scratch has been released to the tile compositor. Fully tiled walls keep
   the existing fast path. Overflow retains that same coarse baseline. */
static uint8_t retain_flat_faces(uint8_t palette) {
    uint8_t top=*(uint8_t *)0xd5a6, bottom=*(uint8_t *)0xd5a7;
    uint8_t col=*(uint8_t *)0xffa8, depth=*(uint8_t *)0xce03;
    /* Resolve foreground shade before every early return. Keep the raw
       tile for coarse rows; only the retained style is clamped below. */
    uint8_t lower=*(uint8_t *)((palette&128) ? 0xd216u : 0xffd5u);
    uint8_t anchor=*(uint8_t *)0xffbb;
    if (palette&128) anchor^=*(uint8_t *)0xffd5;
    int8_t light=(palette&64) ? *(uint8_t *)0xce0a-DEPTH_TILE_BASE :
        9+2*(*(uint8_t *)0xffba&1)
        -((*(uint8_t *)0xffb4>>4)&7)-(anchor>>7)
        -((view_mode&1) ? *(uint8_t *)0xd5aa : 0);
    /* Legacy coarse rows always apply the camera dim, including the rare
       exhausted-pool textured fallback. Preserve that raw tile separately
       from the deferred style, whose textured ramp already carries light. */
    if (!(palette&64)) *(uint8_t *)0xce0a=DEPTH_TILE_BASE+light-
        ((view_mode&1) ? 0 : *(uint8_t *)0xd5aa);
    /* Palette4's middle ink is neutral grey because it also carries the
       status display. A dim source-red lower face uses its dark red ink,
       preserving its exact span and every retained background pixel. */
    if (!(palette&64) && (palette&7)==4 && lower && !LIGHT_GOGGLES &&
        *(uint8_t *)0xd40e<G.level.sectors &&
        *(uint8_t *)0xd40f<G.level.sectors &&
        SECT[*(uint8_t *)0xd40f].palette==2 &&
        SECT[*(uint8_t *)0xd40f].floor>SECT[*(uint8_t *)0xd40e].floor &&
        (SECT[*(uint8_t *)0xd40e].light_ramp&3)<=1) {
        light=0;*(uint8_t *)0xce0a=DEPTH_TILE_BASE;
    }
    if (light<0) light=0;
    else if (light>12) light=12;
    if (*(uint8_t *)0xce05) return *(uint8_t *)0xffd1;
    SWITCH_RAM(1);
    uint8_t writer=FLAT_FACE_PAGE==(SVBK_REG&7) &&
        FLAT_FACE_WRITER[0]==top && FLAT_FACE_WRITER[1]==bottom &&
        FLAT_FACE_WRITER[2]==col && FLAT_FACE_WRITER[3]==POST_WIDTH &&
        FLAT_FACE_WRITER[4]==depth;
    SWITCH_RAM(0);
    if (!writer || *(uint8_t *)0xffd1>=2) flush_flat_face_writer(0);
    if (top>=bottom || bottom>112) {
        flush_flat_face_writer(0);
        return *(uint8_t *)0xffd1;
    }
    /* This existing landmark shader uses fixed highlight tiles rather than
       the ordinary distance ramp, so retain its original edge treatment. */
    if ((palette&128) && *(uint8_t *)0xffdd==FLAT_PIER_MATERIAL) {
        flush_flat_face_writer(0);
        return *(uint8_t *)0xffd1;
    }
    uint8_t long_face=*(uint8_t *)0xffd1>=2;
    /* Plain room walls need both exact boundary tiles as well as riser
       crests. Their silhouette ink alone cannot restore the floor/ceiling
       color outside the span: a CGB attribute colors the whole tile. Keep
       the original horizontal background for the deferred compositor. */
    uint8_t room_edges=long_face && (view_mode&1);
    if (long_face && !room_edges && (!lower || !(top&7))) return *(uint8_t *)0xffd1;
    uint8_t exhausted=0;
    for (uint8_t x=col; x<20 && x<col+POST_WIDTH; ++x) {
        /* Reserve a short offer as one pair. A receiver that began below
           two commands may need both boundary tiles, even when the first
           allocation raises its live count to two. Other columns keep two. */
        uint8_t receiving=0,counted=0;
        for (uint8_t edge=0; edge<(long_face && !room_edges ? 1 : 2); ++edge) {
            uint8_t y=edge ? bottom&248 : top&248;
            if (edge ? !(bottom&7) || ((top&7) && y==(top&248)) : !(top&7)) continue;
            uint8_t lo=top>y ? top-y : 0;
            uint8_t hi=bottom<y+8 ? bottom-y : 8;
            uint8_t row=y>>3, blocked=0, last=FLAT_FACE_NONE;
            for (uint8_t prior=flat_face_first(x,0);prior<FLAT_FACE_SLOTS;
                 prior=flat_face_next(prior,0)) {
                last=prior;
                uint8_t *prior_fields=flat_face_field(prior,0);
                uint8_t record=*prior_fields;
                if (!counted && record!=FLAT_FACE_EMPTY &&
                    !(record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED))) ++receiving;
                if (record==FLAT_FACE_EMPTY || (record&15)!=row) continue;
                uint8_t shape=prior_fields[0x80];
                if (!(record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED)) &&
                    (shape&63)==(lo|((hi-1)<<3)) &&
                    (prior_fields[0x100]&127)==(((uint8_t)light<<3)|(palette&7)) &&
                    prior_fields[0x300]==depth) blocked=1;
                else if (hi>(shape&7) && lo<((shape>>3)&7)+1) {
                    /* A quantized overlap cannot establish ownership. Keep
                       every conflicting command conservative, without ever
                       reassigning an earlier protected fragment's slot. */
                    *prior_fields=record|FLAT_FACE_CONFLICT;
                    blocked=1;
                }
            }
            counted=1;
            if (blocked) continue;
            SWITCH_RAM(1);
            uint8_t slot=FLAT_FACE_COUNT&63;
            if (FLAT_FACE_PAGE==(SVBK_REG&7) && slot>=FLAT_FACE_SLOTS) {
                SWITCH_RAM(0);
                if (reserve_flat_face(x,depth,receiving)) {
                    /* Compaction renumbers every slot; no cached index may
                       survive it, including this column's previous tail. */
                    last=FLAT_FACE_NONE;
                    for (uint8_t prior=flat_face_first(x,0);prior<FLAT_FACE_SLOTS;
                         prior=flat_face_next(prior,0)) last=prior;
                }
                SWITCH_RAM(1);
                slot=FLAT_FACE_COUNT&63;
            }
            if (FLAT_FACE_PAGE!=(SVBK_REG&7) || slot>=FLAT_FACE_SLOTS) {
                FLAT_FACE_COUNT|=128;
                SWITCH_RAM(0);
                exhausted=1;
                for (uint8_t prior=flat_face_first(x,0);prior<FLAT_FACE_SLOTS;
                     prior=flat_face_next(prior,0))
                    *flat_face_field(prior,0)|=FLAT_FACE_OVERFLOW;
                continue;
            }
            FLAT_FACE_COUNT=(FLAT_FACE_COUNT&128)|(slot+1);
            FLAT_FACE_LINKS[slot]=FLAT_FACE_NONE;
            if (last==FLAT_FACE_NONE) FLAT_FACE_HEADS[x]=slot;
            else FLAT_FACE_LINKS[last]=slot;
            SWITCH_RAM(0);
            uint16_t cell=(uint16_t)y*4+x;
            uint8_t old=PERF_TILES[cell], attr=PERF_ATTR[cell];
            uint8_t origin=FLAT_FACE_NONE, known=0, current=0;
            for (uint8_t prior=flat_face_first(x,0);prior<slot;
                 prior=flat_face_next(prior,0)) {
                uint8_t *prior_fields=flat_face_field(prior,0);
                uint8_t record=*prior_fields;
                if ((record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED)) || (record&15)!=row) continue;
                if (origin==FLAT_FACE_NONE) origin=prior;
                current|=record&FLAT_FACE_CURRENT_BG;
                uint8_t style=prior_fields[0x100]&127;
                if ((old==prior_fields[0x200] && attr==prior_fields[0x280]) ||
                    (old==DEPTH_TILE_BASE+(style>>3) && (attr&7)==(style&7) && !(attr&8))) known=1;
            }
            /* A previous same-cell face may already have made its coarse
               fill. Carry the oldest background through that proven write,
               rather than treating the earlier wall as horizontal scenery. */
            if (origin!=FLAT_FACE_NONE && (known || current)) {
                uint8_t *origin_fields=flat_face_field(origin,0);
                old=origin_fields[0x200];attr=origin_fields[0x280];
            }
            uint8_t *fields=flat_face_field(slot,0);
            *fields=row|current;
            fields[0x80]=lo|((hi-1)<<3)|
                (((view_mode&1) && row>=*(uint8_t *)0xffd2 &&
                  row<(uint8_t)(*(uint8_t *)0xffd2+*(uint8_t *)0xffd1)) ? FLAT_FACE_COARSE : 0);
            fields[0x100]=((uint8_t)light<<3)|(palette&7)|(slot ? 0 : 128);
            FLAT_FACE_PENDING|=128;
            fields[0x200]=old;
            fields[0x280]=attr;
            fields[0x300]=depth;
        }
    }
    /* A rejected sub-tile face must still have an ordinary coarse fallback.
       Do not round any of this offer inward when even one lane exhausted the
       pool. Flat-only coarse-backed donation can trade refinement for a
       nearer face; a saved-only or textured boundary never donates. */
    if (exhausted && !*(uint8_t *)0xffd1) {
        uint8_t begin=top>>3, end=(bottom+7u)>>3;
        *(uint8_t *)0xffd2=begin;
        *(uint8_t *)0xffd1=end-begin;
        uint16_t cell=(uint16_t)begin*32u+col;
        *(uint8_t *)0xffce=cell;
        *(uint8_t *)0xffcf=0xd0u+(cell>>8);
    }
    if (exhausted) {
        uint8_t begin=*(uint8_t *)0xffd2,end=begin+*(uint8_t *)0xffd1;
        for (uint8_t x=col;x<20 && x<col+POST_WIDTH;++x) {
            for (uint8_t prior=flat_face_first(x,0);prior<FLAT_FACE_SLOTS;
                 prior=flat_face_next(prior,0)) {
                uint8_t record=*flat_face_field(prior,0),row=record&15;
                if ((record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED)) ||
                    row<begin || row>=end || depth>*flat_face_field(prior,5)) continue;
                uint16_t cell=(uint16_t)row*32u+x;
                /* Exact near-wall clipping already ran before this offer.
                   Only a still-owned saved background authorizes keeping
                   its surviving face over this known coarse fallback write.
                   Shader/color similarity alone never grants ownership. */
                if (PERF_TILES[cell]==*flat_face_field(prior,3) &&
                    PERF_ATTR[cell]==*flat_face_field(prior,4))
                    *flat_face_field(prior,0)=record|FLAT_FACE_CURRENT_BG;
            }
        }
        flush_flat_face_writer(0);
    } else if (writer) {
        SWITCH_RAM(1);
        FLAT_FACE_WRITER[0]=FLAT_FACE_NONE;
        SWITCH_RAM(0);
    }
    /* A texture or authored panel joint can replace the saved background
       with a pattern that the plain boundary compositor cannot own. Keep
       those shaders in complete interior rows ONLY when every rendered lane
       has its exact boundary queued. Boundary tiles use precise plain
       dither; interior panel joints retain their authored phase. Rejected or
       conflicting offers keep the original coarse fallback. */
    if (!exhausted && ((view_mode&1) ? (palette&64) :
        ((palette&128) && !(*(uint8_t *)0xffc7&0xe8))) && POST_WIDTH && col<20) {
        uint8_t begin=*(uint8_t *)0xffd2;
        uint8_t end=begin+*(uint8_t *)0xffd1;
        for (uint8_t edge=0;edge<2;++edge) {
            uint8_t y=edge ? bottom&248 : top&248;
            if (edge ? (!(view_mode&1) && long_face) || !(bottom&7) || end<=bottom/8 :
                       !(top&7) || begin>=(top+7)/8) continue;
            uint8_t lo=top>y ? top-y : 0;
            uint8_t hi=bottom<y+8 ? bottom-y : 8;
            uint8_t shape=lo|((hi-1)<<3),covered=1;
            for (uint8_t x=col;x<20 && x<col+POST_WIDTH;++x) {
                uint8_t found=0;
                for (uint8_t slot=flat_face_first(x,0);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,0)) {
                    uint8_t *fields=flat_face_field(slot,0);
                    uint8_t record=*fields;
                    if (record==FLAT_FACE_EMPTY ||
                        (record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED)) ||
                        (record&15)!=(y>>3) || (fields[0x80]&63)!=shape ||
                        (fields[0x100]&127)!=(((uint8_t)light<<3)|(palette&7)) ||
                        fields[0x300]!=depth) continue;
                    found=1;
                }
                if (!found) { covered=0;break; }
            }
            if (covered) {
                if (edge) --end;
                else ++begin;
            }
        }
        *(uint8_t *)0xffd2=begin;
        *(uint8_t *)0xffd1=end>begin ? end-begin : 0;
        /* These boundary rows are no longer part of this shader's complete
           fill. Do not leave a coarse-writer certificate on a saved-only
           fragment; capacity donation and cosmetic stamps require real ink. */
        if (view_mode&1) {
            for (uint8_t x=col;x<20 && x<col+POST_WIDTH;++x) {
                for (uint8_t slot=flat_face_first(x,0);slot<FLAT_FACE_SLOTS;
                     slot=flat_face_next(slot,0)) {
                    uint8_t *fields=flat_face_field(slot,0),row=*fields&15;
                    if (fields[0x300]==depth &&
                        (fields[0x100]&127)==(((uint8_t)light<<3)|(palette&7)) &&
                        (row<begin || row>=end)) fields[0x80]&=~FLAT_FACE_COARSE;
                }
            }
        }
        uint16_t cell=(uint16_t)begin*32u+col;
        *(uint8_t *)0xffce=cell;
        *(uint8_t *)0xffcf=0xd0u+(cell>>8);
    }
    return *(uint8_t *)0xffd1;
}

/* Ordinary callers retain their public BANKED ABI. The panel shader is in
   this same translation unit and calls the native fastcall core directly,
   avoiding both a mismatched SP+6 argument and a second banked call frame. */
uint8_t queue_flat_faces(uint8_t palette) BANKED {
    return retain_flat_faces(palette);
}

/* Convert a packed CGB palette before it reaches VRAM. Dithered and
   dithered + color share exactly the same projected tiles and shade indices. */
void grayscale_palette(uint8_t *colors, uint8_t entries) BANKED {
    while (entries--) {
        uint8_t lo = colors[0], hi = colors[1];
        uint8_t r = lo & 31, g = (lo >> 5) | ((hi & 3) << 3), b = hi >> 2;
        uint8_t light = (2u*r + 5u*g + b + 4u) >> 3;
        colors[0] = light | (light << 5);
        colors[1] = (light << 2) | (light >> 3);
        colors += 2;
    }
}

/* Ordered coverage between adjacent native palette entries. The pattern
   stays fixed on the LCD as a face moves or changes its distance bucket. */
#define DITHER_CELL(a,b,c,d) {a,b,c,d}
static const uint8_t dither_tiles[13][4] = {
        DITHER_CELL(0x00, 0x00, 0x00, 0x00),
        DITHER_CELL(0xaa, 0x00, 0x00, 0x00),
        DITHER_CELL(0xaa, 0x00, 0x55, 0x00),
        DITHER_CELL(0xff, 0x00, 0x55, 0x00),
        DITHER_CELL(0xff, 0x00, 0xff, 0x00),
        DITHER_CELL(0x55, 0xaa, 0xff, 0x00),
        DITHER_CELL(0x55, 0xaa, 0xaa, 0x55),
        DITHER_CELL(0x00, 0xff, 0xaa, 0x55),
        DITHER_CELL(0x00, 0xff, 0x00, 0xff),
        DITHER_CELL(0xaa, 0xff, 0x00, 0xff),
        DITHER_CELL(0xaa, 0xff, 0x55, 0xff),
        DITHER_CELL(0xff, 0xff, 0x55, 0xff),
        DITHER_CELL(0xff, 0xff, 0xff, 0xff),
};
#undef DITHER_CELL

/* This banked ABI places dst at SP+6 and light at SP+8. Each native
   pattern repeats four bytes four times. Keep those bytes in registers so
   the copy needs no stack frame, nested call, or SRAM remap-kernel storage. */
void write_dither_tile(uint8_t *dst, uint8_t light) BANKED NAKED {
    dst; light;
    __asm
        ldhl sp,#6
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ldhl sp,#8
        ld a,(hl)
        add a,a
        add a,a
        ld l,a
        ld h,#0
        ld bc,#_dither_tiles
        add hl,bc
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld a,(hl+)
        ld l,(hl)
        ld h,a
        .rept 4
            ld a,b
            ld (de),a
            inc de
            ld a,c
            ld (de),a
            inc de
            ld a,h
            ld (de),a
            inc de
            ld a,l
            ld (de),a
            inc de
        .endm
        ret
    __endasm;
}

void load_flat_steps(void) BANKED {
    /* The caller has disabled the LCD and selected VRAM bank 1. */
    for (uint8_t i = 0; i < sizeof(flat_step_tiles)/sizeof(flat_step_tiles[0]); ++i) {
        const uint8_t *tile = flat_step_tiles[i];
        uint8_t *destination = (uint8_t *)(0x9000 + (int16_t)(int8_t)tile[0] * 16);
        memcpy(destination, tile + 1, 16);
    }
    write_dither_tile((uint8_t *)0x9050, 6);  /* Concrete floor, mid-distance. */
    VBK_REG = 0;
    memcpy((void *)0x9150, sky_tiles, sizeof(sky_tiles));
    for (uint8_t level = 0; level <= 12; ++level)
        write_dither_tile((uint8_t *)(0x9000 + 16 * (DEPTH_TILE_BASE + level)), level);
    VBK_REG = 1;
}

static uint8_t phase(int16_t edge) {
    return edge <= -1 ? 0 : edge >= 9 ? 10 : (uint8_t)(edge + 1);
}

void paint_flat_step(void) BANKED {
    uint8_t top = *(uint8_t *)0xd5a6, bottom = *(uint8_t *)0xd5a7;
    uint8_t col = *(uint8_t *)0xffa8;
    uint8_t anchor = *(uint8_t *)0xffbb + *(uint8_t *)0xffd5;
    uint8_t key = (anchor & 127) | ((*(uint8_t *)0xffba & 1) << 7);
    /* Four projected elevations fit in the hidden end of map row zero.
       Match the preceding column on this face before choosing its slope. */
    uint8_t *prior = (uint8_t *)0xd014 + 3 * ((anchor >> 3) & 3);
    int16_t delta = 0;
    if (col && prior[0] == col && prior[1] == key)
        delta = (int16_t)top - prior[2];
    prior[0] = col + 1;
    prior[1] = key;
    prior[2] = top;
    uint8_t inclined = (delta >= 2 && delta <= 8) || (delta <= -2 && delta >= -8);
    uint8_t flip = inclined && delta < 0 ? 32 : 0;
    uint8_t first = top && inclined ? top - 1 : top;
    for (uint8_t y = first & 248; y < 112 && y < bottom + inclined; y += 8) {
        const uint8_t *span = flat_step_spans[(inclined ? 121 : 0)
                              + phase((int16_t)top - y) * 11 + phase((int16_t)bottom - y)];
        if (span[1]) {
            uint16_t cell = (uint16_t)y * 4 + col;
            PERF_TILES[cell] = span[0];
            PERF_ATTR[cell] = span[1] ^ flip;
        }
    }
}

/* HL advances through a clipped map column. D is the V stride and E the
   distance to the next 64-unit joint. Only a joint needs a sub-tile phase. */
static void cabinet_span(uint8_t *cell, uint16_t style_phase) NAKED {
    cell; style_phase;
    __asm
        ld h,d
        ld l,e
        ld e,c
        ld c,b                  ; 0 = lit upright, 1 = shaded upright, 3 = glass
        ldh a,(#0xffbf)
        ld d,a
        ldh a,(#0xffd1)
        ld b,a
        or a
        ret z
        ld a,c
        dec a
        jr z,47104$
        ld a,d
        cp #64
        jr nc,47105$
47100$:
        ld a,e
        cp d
        jr nc,47101$
        push bc
        ld c,#0
        ; Floor(8 * distance / stride), with both operands below 64.
        .rept 3
            add a,a
            sub d
            .db 0x30,0x01       ; jr nc over add d
            add d
            ccf
            rl c
        .endm
        ld a,c
        pop bc
        bit 0,c
        jr nz,47102$
        add #124
        ld (hl),a
        xor a
        jr 47103$
47102$:
        ; Two glass patterns, mirrored vertically for the lower four phases.
        push de
        ld d,#11
        bit 2,a
        jr z,47107$
        xor #7
        ld d,#75
47107$:
        rrca
        and #1
        add #FLAT_GLASS_SEAM
        ld (hl),a
        ld a,d
        pop de
        jr 47103$
47101$:
        ld (hl),#FLAT_WALL_LIGHT
        ld a,c
47103$:
        inc h
        inc h
        ld (hl),a
        dec h
        dec h
        ld a,e
        sub d
        and #127
        ld e,a
        ld a,l
        add #32
        ld l,a
        jr nc,47108$
        inc h
47108$:
        dec b
        jr nz,47100$
        ret
47104$:
        ld e,#FLAT_WALL_SHADOW
        ld c,#0
        jr 47106$
47105$:
        ld e,#FLAT_WALL_LIGHT
47106$:
        ld (hl),e
        inc h
        inc h
        ld (hl),c
        dec h
        dec h
        ld a,l
        add #32
        ld l,a
        jr nc,47109$
        inc h
47109$:
        dec b
        jr nz,47106$
        ret
    __endasm;
}

/* The original COMPTILE is two 64-unit cabinet modules. Keep their steel
   uprights and panel joints using the same clipped UV projection as the
   texture path, so the joints recede along the wall as the player turns. */
void paint_flat_cabinet(uint8_t u) BANKED {
    uint8_t frame = (uint8_t)(u + 48) < 96;
    uint8_t style = frame ? !(*(uint8_t *)0xffba & 1) : 3;
    uint8_t row = *(uint8_t *)0xffd2, stride = *(uint8_t *)0xffbf;
    uint8_t v = (*(uint8_t *)0xffbb + *(uint8_t *)0xffd5 - *(uint8_t *)0xffc2) * 2
                + *(uint8_t *)0xffbe + row * stride - stride / 2;
    uint16_t cell = (uint16_t)row * 32 + *(uint8_t *)0xffa8;
    cabinet_span(PERF_TILES + cell, ((uint16_t)style << 8) | (-v & 127));
}

/* Keep the old coarse lip only when no exact crest survived. Repainting a
   retained boundary here changes its saved background and correctly makes
   the deferred compositor reject it. The queue owns this tile only while
   its interval, depth and original background all still match. */
void paint_platform_lip(uint16_t span) BANKED {
    uint8_t top = span, bottom = span >> 8;
    uint8_t clip_top = *(uint8_t *)0xff9d, clip_bottom = *(uint8_t *)0xff9e;
    if (top <= clip_top || bottom < top + 12 || clip_bottom < top + 8) return;
    uint16_t cell = (uint16_t)(top & 248u)*4u + *(uint8_t *)0xffa8;
    uint8_t col=*(uint8_t *)0xffa8;
    if ((top&7) && col<20 && POST_WIDTH && (FLAT_FACE_PENDING&128)) {
        for (uint8_t x=col;x<20 && x<col+POST_WIDTH;++x) {
            uint8_t found=0;
            for (uint8_t slot=flat_face_first(x,0);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,0)) {
                uint8_t *fields=flat_face_field(slot,0),record=*fields;
                if (record!=FLAT_FACE_EMPTY &&
                    !(record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED|FLAT_FACE_CURRENT_BG)) &&
                    (record&15)==(top>>3) && (fields[0x80]&63)==((top&7)|(7<<3)) &&
                    fields[0x300]==*(uint8_t *)0xce03 &&
                    fields[0x200]==PERF_TILES[cell+x-col] &&
                    fields[0x280]==PERF_ATTR[cell+x-col]) found=1;
            }
            if (!found) goto coarse_lip;
        }
        return;
    }
coarse_lip:
    PERF_TILES[cell] = 44 + (top & 7);
    PERF_ATTR[cell] = PERF_ATTR[cell+32] & 7;
}

void use_flat_landmarks(void) BANKED {
    if (view_mode) memcpy(PERF_SKY, sky_lookup, sizeof(sky_lookup));
    for (uint8_t i = 0; i < sizeof(door_materials); ++i) {
        uint8_t id = door_materials[i];
        uint8_t *style = (uint8_t *)0xb000 + 4u*id + 3;
        if (view_mode) *style |= 32;
        else if (!textured_sill[i]) *style &= ~32u;
    }
}

/* Compute the clipped span's V exactly. The starting row is 0..14,
   so four masked additions replace the general SM83 multiplier. */
static void flat_v(void) NAKED {
    __asm
        ldh a,(#0xffbb)
        ld hl,#0xffd5
        add (hl)
        ld hl,#0xffc2
        sub (hl)
        add a
        ld hl,#0xffbe
        add (hl)
        ld c,a
        ldh a,(#0xffbf)
        ld b,a
        ldh a,(#0xffd2)
        .rept 4
            rra
            jr nc,.+7
            ld e,a
            ld a,c
            add b
            ld c,a
            ld a,e
            sla b
        .endm
        ld a,c
        ret
    __endasm;
}

/* One aligned sixteen-value relief column covers the live door. The
   source phase, palette, destination and row count stay in registers. */
void paint_flat_door(uint8_t u) BANKED NAKED {
    u;
    __asm
        ldhl sp,#6
        ld a,(hl)
        and #0xf0
        ld e,a
        ld hl,#_door_materials
        ldh a,(#0xffdd)
        ld b,#0
49280$:
        cp (hl)
        jr z,49281$
        inc hl
        inc b
        ld c,a
        ld a,b
        cp #5
        ld a,c
        jr c,49280$
49281$:
        ld hl,#_door_relief
        ld a,h
        add b
        ld h,a
        ld d,#0
        add hl,de
        push hl
        call _flat_v
        ld c,a
        ldh a,(#0xffb4)
        rlca
        rlca
        rlca
        and #7
        ld b,a
        ldh a,(#0xffba)
        and #1
        add b
        ld b,a
        ld a,#DEPTH_TILE_BASE
        sub b
        ld (#0xce0a),a
        ldh a,(#0xffc7)
        and #7
        ld (#0xce0b),a
        ld hl,#0xffce
        ld a,(hl+)
        ld d,(hl)
        ld e,a
        ldh a,(#0xffd1)
        ld b,a
        pop hl
        or a
        ret z
49282$:
        push hl
        ld a,c
        swap a
        and #15
        add l
        ld l,a
        jr nc,49283$
        inc h
49283$:
        ld a,(#0xce0a)
        add (hl)
        ld (de),a
        set 1,d
        ld a,(#0xce0b)
        ld (de),a
        res 1,d
        pop hl
        ldh a,(#0xffbf)
        add c
        ld c,a
        ld a,e
        add #32
        ld e,a
        jr nc,49284$
        inc d
49284$:
        dec b
        jr nz,49282$
        ret
    __endasm;
}

void flat_sky_tile(uint8_t id, uint8_t *pixels) BANKED {
    memcpy(pixels, sky_tiles + ((uint16_t)(id-21) << 4), 16);
}

#include "flat_ceiling_shades.inc"
#include "ceiling_openings.inc"

/* The offscreen columns of the background maps hold one ray's ceiling span.
   The textured deck beneath that ray is saved before any walls overwrite it. */
#define CEILING_END (*(uint8_t *)0xd214)
#define CEILING_OWNER (*(uint8_t *)0xd215)
/* Keep the seven pristine ceiling rows outside the deferred face queue.
   D3C0..DF is the door splice; D3F0 begins room metadata. These fourteen
   bytes belong to the active render page, not WRAM7's similarly named data. */
#define DECK_TILES ((uint8_t *)0xd3e0)
#define DECK_ATTR ((uint8_t *)0xd3e7)

void save_ceiling_deck(void) BANKED NAKED {
    __asm
        ldh a,(#0xffa8)
        ld l,a
        ld h,#0xd0
        ld bc,#0xd3e0
        ld de,#0xd3e7
        ; The seven ceiling rows fit in one page of each tile map.
        .rept 7
        ld a,(hl)
        ld (bc),a
        set 1,h
        ld a,(hl)
        ld (de),a
        res 1,h
        inc c
        inc e
        ld a,l
        add #32
        ld l,a
        .endm
        ret
    __endasm;
}

uint8_t missing_upper_face(void) BANKED NAKED {
    __asm
        ld a,(#0xc196)
        add #<(_opening_starts)
        ld l,a
        ld a,#>(_opening_starts)
        adc #0
        ld h,a
        ld a,(hl+)
        ld b,a
        ld a,(hl)
        sub b
        ret z
        ld c,a
        ld a,b
        add a
        add #<(_open_upper_faces)
        ld l,a
        ld a,#>(_open_upper_faces)
        adc #0
        ld h,a
        ld a,(#0xd40e)
        ld d,a
        ld a,(#0xd40f)
        ld e,a
50970$:
        ld a,(hl+)
        cp e
        ld a,(hl+)
        jr nz,50971$
        cp d
        jr z,50972$
50971$:
        dec c
        jr nz,50970$
        xor a
        ret
50972$:
        ld a,#1
        ret
    __endasm;
}

/* A certified horizontal writer replaces the background underneath retained
   wall pixels. Its exact span already clipped those pixels, so its remaining
   fragments must compose over the new plane rather than be invalidated as an
   unacknowledged wall on the next column. Empty rounded fills acknowledge the
   visit without claiming any hardware cell. */
static void acknowledge_ceiling_writer(uint16_t span,uint16_t rows) {
    if (*(uint8_t *)0xce05 || !(FLAT_FACE_PENDING&128)) return;
    uint8_t col=*(uint8_t *)0xffa8,depth=*(uint8_t *)0xce03;
    SWITCH_RAM(1);
    uint8_t owned=FLAT_FACE_PAGE==(SVBK_REG&7) &&
        FLAT_FACE_WRITER[0]==(uint8_t)span &&
        FLAT_FACE_WRITER[1]==(uint8_t)(span>>8) &&
        FLAT_FACE_WRITER[2]==col && FLAT_FACE_WRITER[3]==POST_WIDTH &&
        FLAT_FACE_WRITER[4]==depth;
    if (owned) FLAT_FACE_WRITER[0]=FLAT_FACE_NONE;
    SWITCH_RAM(0);
    if (!owned) return;
    uint8_t first=rows,limit=rows>>8;
    for (uint8_t x=col;x<20 && x<col+POST_WIDTH;++x) {
        for (uint8_t slot=flat_face_first(x,0);slot<FLAT_FACE_SLOTS;
             slot=flat_face_next(slot,0)) {
            uint8_t *field=flat_face_field(slot,0),record=*field,row=record&15;
            if (record==FLAT_FACE_EMPTY || (record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED)) ||
                row<first || row>=limit) continue;
            *field=record|FLAT_FACE_CURRENT_BG;
        }
    }
}

static void ceiling_span(uint8_t sector, uint8_t start, uint8_t end) {
    const Sector *s = &SECT[sector];
    int16_t height = (int16_t)s->ceil - G.view_floor;
    if (!(s->flags&2) && height < 6) return; /* Doom culls planes below the eye. */
    /* This painter owns only the seven rows above the horizon, including
       sky sectors whose authored ceiling can project below the eye. */
    if (end>56) end=56;
    if ((s->light_ramp&SECTOR_CEILING_RED) || FEATURE_CEILING_SEEN)
        record_feature_ceiling_span(start|((uint16_t)end<<8),sector);
    /* A nearer ceiling can restore the same flat tile that was present
       before a far wall. Tile equality does not grant that wall ownership.
       Retain the actual plane interval even when it covers no whole rows. */
    uint8_t row = (start+4u)>>3, limit = (end+4u)>>3;
    if (limit > 7) limit = 7;
    if ((FLAT_FACE_PENDING&128) && start<end) {
        uint16_t span=start | ((uint16_t)end<<8);
        clip_flat_face_span(span);
        acknowledge_ceiling_writer(span,row | ((uint16_t)limit<<8));
    }
    if (row >= limit) return;
    uint8_t col = *(uint8_t *)0xffa8;
    uint8_t *cell = PERF_TILES + 32u*row + col;
    if (s->flags & 2) {
        uint8_t bearing = view_mode || (SECT[G.zone].flags & 2)
                        ? ((uint8_t *)0xd530)[col] : *(uint8_t *)0xffb5 >> 3;
        const uint8_t *sky = (uint8_t *)0xb700 + 32u*row + bearing;
        uint8_t attr = view_mode ? 0 : 8;
        do {
            *cell = *sky; cell[512] = attr;
            cell += 32; sky += 32;
        } while (++row < limit);
        return;
    }
    if (!view_mode && !(SECT[G.zone].flags & 2)) {
        do {
            *cell = DECK_TILES[row]; cell[512] = DECK_ATTR[row];
            cell += 32;
        } while (++row < limit);
        return;
    }
    /* The base pass chooses one distance ramp per view. A plane seen
       through a portal must use the same row phase as the neighboring
       ray, including rays which terminate without crossing a portal. */
    const uint8_t *shade = view_mode ? (const uint8_t *)0xd514
        : ceiling_shades[height > 25 ? 19 : (uint8_t)(height - 6)];
    do {
        *cell = shade[row]; cell[512] = 13;
        cell += 32;
    } while (++row < limit);
}

/* In far-to-near wall order, draw only the interval owned by the sector
   beyond this opening. The next boundary supplies the nearer plane. */
void cross_ceiling(uint16_t edges) BANKED {
    uint8_t near = *(uint8_t *)0xd40e, far = *(uint8_t *)0xd40f;
    ceiling_span(far, edges >> 8, CEILING_END);
    CEILING_END = (uint8_t)edges;
    CEILING_OWNER = near;
}

void finish_ceiling(void) BANKED {
    ceiling_span(CEILING_OWNER, 0, CEILING_END);
}


/* Set up the whole panel in registers. Preserve the actual projected V and
   stride when locating a joint: rounding each column independently makes a
   straight world-space rail move up and down across neighboring strips. */
void paint_panel_rails(uint8_t u) BANKED NAKED {
    u;
    __asm
        ldhl sp,#6
        ld c,(hl)
        ldh a,(#0xffdd)
        cp #FLAT_TAN_PANEL
        jr z,49361$
        cp #(FLAT_PIER_MATERIAL+2)
        jr z,49361$
        xor a
        ld b,a
        ld e,#2
        ld a,c
        add #6
        and #127
        cp #18
        jr nc,49362$
        ldh a,(#0xffbf)
        cp #70
        jr nc,49362$
        ld b,e
        jr 49362$
49361$:
        ld a,c
        add #64
        rlca
        and #1
        ld b,a
        ld e,a
49362$:
        ld a,b
        ld (#0xce0b),a
        ld a,e
        ld (#0xce0d),a
        ldh a,(#0xffb4)
        swap a
        and #15
        cp #7
        jr c,49363$
        ld a,#6
49363$:
        ld c,a
        ldh a,(#0xffbb)
        ld hl,#0xffd5
        xor (hl)
        rlca
        and #1
        add c
        ld c,a
        ld a,#10
        sub c
        ld b,a
        ldh a,(#0xffdd)
        cp #FLAT_GREEN_PANEL
        jr nz,49364$
        dec b
        dec b
        jr 49365$
49364$:
        cp #(FLAT_PIER_MATERIAL+1)
        jr nz,49365$
        ld a,b
        cp #8
        jr nc,49365$
        inc b
49365$:
        ; A lower sidedef is vertical relief below its horizontal support.
        ; Keep its lighting distinct from that support even when the panel
        ; reduced artwork maps both surfaces to the same native grey. Apply
        ; the same two-grade face shadow to every panel riser, preserving its
        ; projected span and the authored rails inside it.
        ld a,(#0xd216)
        or a
        jr z,54670$
        ld a,b
        sub #2
        jr nc,54671$
        xor a
54671$:
        ld b,a
54670$:
        ld a,b
        add #DEPTH_TILE_BASE
        ld (#0xce0a),a
        ld a,b
        cp #7
        ld a,#51
        jr c,49366$
        ld a,#131
49366$:
        ld (#0xce0c),a
        ; The panel material used to bypass the ordinary edge queue. Preserve
        ; both projected boundary tiles before its complete-row shader can
        ; color the adjacent horizontal surface. The queue uses the resolved
        ; panel light/palette and leaves its authored rail phase untouched.
        ld a,(#0xce0b)
        or #192
        call _retain_flat_faces
        ldh a,(#0xffd1)
        or a
        ret z
        ld (#0xce0f),a
        ldh a,(#0xffbf)
        cp #96
        jp nc,49371$
        ; Anchor the joint phase at the exact horizon (row seven). The
        ; texture sampler rounds its starting V and stride independently;
        ; reusing both lets the rail move between neighboring columns.
        ldh a,(#0xffbf)
        ld b,a
        add a
        add a
        add a
        sub b
        ld c,a
        ldh a,(#0xffbb)
        ld hl,#0xffd5
        add (hl)
        ld hl,#0xffc2
        sub (hl)
        add a
        sub c
        ld c,a
        ldh a,(#0xffbf)
        ld b,a
        ldh a,(#0xffd2)
        .rept 4
            rra
            jr nc,.+7
            ld e,a
            ld a,c
            add b
            ld c,a
            ld a,e
            sla b
        .endm
        ld a,c
        ld (#0xce0e),a
        ld hl,#0xffce
        ld a,(hl+)
        ld d,(hl)
        ld e,a
49367$:
        ld a,(#0xce0e)
        ld b,a
        ld a,#84
        sub b
        ld c,a
        ld a,#222
        sub b
        cp c
        jr nc,54810$
        ld c,a
54810$:
        ldh a,(#0xffbf)
        cp c
        jr c,49368$
        jr z,49368$
        ld b,a
        ld a,c
        ld c,#0
        ; Three remainder bits give floor(8*delta/stride). Delta is less
        ; than stride<96, so the doubled remainder never overflows A.
        .rept 3
            add a
            sla c
            cp b
            jr c,.+4
            sub b
            inc c
        .endm
        ld a,c
        inc a
        ld hl,#0xce0c
        add (hl)
        jr 49369$
49368$:
        ld hl,#0xce0a
        ld a,(hl)
49369$:
        ld (de),a
        inc l
        set 1,d
        ld a,(hl)
        ld (de),a
        res 1,d
        ld a,e
        add #32
        ld e,a
        jr nc,49370$
        inc d
49370$:
        ldh a,(#0xffbf)
        ld hl,#0xce0e
        add (hl)
        ld (hl+),a
        dec (hl)
        jr nz,49367$
        ret
49371$:
        ld hl,#0xffce
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld a,(#0xce0b)
        ld c,a
        ld a,(#0xce0a)
        ld d,a
        ld a,(#0xce0f)
        ld b,a
49372$:
        ld (hl),d
        set 1,h
        ld (hl),c
        res 1,h
        ld a,l
        add #32
        ld l,a
        jr nc,49373$
        inc h
49373$:
        dec b
        jr nz,49372$
        ret
    __endasm;
}
