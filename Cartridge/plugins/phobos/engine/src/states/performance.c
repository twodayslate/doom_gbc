#pragma bank 255
#include "doom.h"
#include "performance_tables.inc"
#include "flat_walls.inc"
#include "step_materials.inc"

uint8_t correct_plane_crossing(uint16_t sectors,uint8_t guess) BANKED;
void reconcile_plane_crossings(void) BANKED;
void finalize_opaque_hit(void) BANKED;
void record_plane_crest(void) BANKED;
uint8_t plane_wall_bottom(RayHit *hit,uint16_t span) BANKED;
void scan_far_wall(void) BANKED;
void project_far_wall(void) BANKED;
/* Let the C compiler bridge the near register ABI and the banked call ABI. */
static uint8_t query_plane_crossing(uint16_t sectors,uint8_t guess) {
    return correct_plane_crossing(sectors,guess);
}
static uint8_t clip_plane_wall(RayHit *hit,uint16_t span) { return plane_wall_bottom(hit,span); }



/* Wall texture maps are column-major. B holds a continuously advancing
   world-space V coordinate in half units. The patched shift selects a mip. */
extern const uint8_t span_kernel_end;
static void span_kernel(void) NAKED {
    __asm
        ; DE = destination, B = initial V, C = visible tile count.
        ldh a,(#0xffc8)
        call _pcm_map_render_bank
_blit_next::
        ld a,b
        swap a
_blit_level::
        rlca
_blit_mask::
        and #31
_blit_column::
        or #0
        ld l,a
_blit_page::
        ld h,#0
        ld a,(hl)
_blit_dispatch::
        ; Common panels contain native tile IDs. For level-specific art
        ; the first two bytes are patched to JR _blit_mapped.
        ld (de),a
        inc d
        inc d
_blit_color::
        ld a,#0
_blit_store::
        ld (de),a
        dec d
        dec d
        ld a,e
        add #32
        ld e,a
        jr nc,_blit_advance
        inc d
_blit_advance::
        ld a,b
_blit_step::
        add #0
        ld b,a
        dec c
        jr nz,_blit_next
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret
_blit_mapped::
        ld l,a
_blit_translation::
        ld h,#0
        ld a,(hl)
        ld (de),a
        inc d
        inc d
        inc h
        ld a,(hl)
_blit_reflection_color::
        xor #0
        jr _blit_store
_span_kernel_end::
    __endasm;
}

void install_span_kernel(void) BANKED {
    memcpy((void *)0xdf00, span_kernel, (uint16_t)&span_kernel_end - (uint16_t)span_kernel);
}


#define SURFACE_BLOCKS ((SurfaceBlock *)0xb300u)
#define CAMERA_PHASE (*(uint8_t *)0xffc1u)
#define EYE (*(uint8_t *)0xffc2u)
#define LAST_CX (*(int16_t *)0xb1f6u)
#define LAST_CY (*(int16_t *)0xb1f8u)
#define LAST_FLOOR (*(int16_t *)0xd524u)
#define CACHE_X (*(uint16_t *)0xd550u)
#define CACHE_Y (*(uint16_t *)0xd552u)
#define CACHE_ENABLED (*(uint8_t *)0xd554u)
#define CACHE_EPOCH (*(uint8_t *)0xd555u)
void invalidate_rays(void) BANKED;
void prepare_view(void) BANKED;
static void fetch_surface(void) NAKED {
    __asm
        ldh a,(#0xffde)
        cp d
        jr nz,47414$
        ld a,e
        ld hl,#0xffdf
        cp (hl)
        jr nz,47414$
        ldh a,(#0xffda)
        ld hl,#0xffdb
        cp (hl)
        ret z
47414$:
        ldh a,(#0xffda)
        ldh (#0xffdb),a
        ld a,d
        ldh (#0xffde),a
        ld a,e
        ldh (#0xffdf),a
        push de
        ; 8x8 blocks, each containing 8x8 surface descriptors.
        ld a,d
        and #14
        swap a
        ld c,a
        ld a,e
        and #56
        rrca
        or c
        ld l,a
        ld h,#0xb3
        ld a,d
        rrca
        and #128
        ld c,a
        ld a,e
        and #192
        rrca
        or c
        ld c,a
        ld a,e
        and #7
        add a
        add a
        or c
        ld c,a
        call 0xd480
        pop de
        ldh a,(#0xffb8)
        cp #192
        ret c
        and #63
        ld l,a
        ld a,#1
        ld (#0x4000),a
        ldh a,(#0xffba)
        and #1
        ld c,a
        ldh a,(#0xffda)
        cp c
        jr nz,48700$
        ld h,#0xbd
        ld a,(hl)
        ldh (#0xffb8),a
        jr 48701$
48700$:
        ld a,l
        add a
        add a
        ld l,a
        ld h,#0xa3
        ld a,(hl+)
        ldh (#0xffb8),a
        ld a,(hl+)
        ldh (#0xffb9),a
        ld a,(hl+)
        ldh (#0xffba),a
        ld a,(hl)
        ldh (#0xffbb),a
48701$:
        xor a
        ld (#0x4000),a
        ret
    __endasm;
}
/* A front-facing aligned wall has one perpendicular depth across the
   whole screen. Recover it from its grid plane before choosing a mip or
   vertical phase; rounding twenty radial distances bends straight rails. */
static void axial_depth(void) NAKED {
    __asm
        ld a,(#0xc197)
        and #63
        ret nz
        ld a,(#0xd405)
        ld b,a
        ldh a,(#0xffba)
        and #1
        cp b
        ret nz
_axial_hit_distance::
        ld a,(#0xc197)
        rlca
        rlca
        and #1
        cp b
        ret z
        ld a,b
        or a
        jr z,47811$
        ld a,e
        and #63
        ld b,a
        ldh a,(#0xffb0)
        and #63
        ld c,a
        ld a,(#0xc182)
        jr 47812$
47811$:
        ; The low six row bits occupy address bits 6..11.
        ld a,e
        rlca
        rlca
        and #3
        ld b,a
        ld a,d
        add a
        add a
        or b
        and #63
        ld b,a
        ldh a,(#0xffb0)
        rlca
        rlca
        and #3
        ld c,a
        ldh a,(#0xffb1)
        add a
        add a
        or c
        and #63
        ld c,a
        ld a,(#0xc184)
47812$:
        and #15
        add #2
        srl a
        srl a
        ld e,a
        ld a,(#0xc197)
        bit 7,a
        jr nz,47813$
        ld a,b
        sub c
        add a
        add a
        sub e
        jr 47814$
47813$:
        ld a,c
        sub b
        dec a
        add a
        add a
        add e
47814$:
        ldh (#0xffd6),a
        ret
    __endasm;
}
/* A is the shape of the source linedef. FFDA identifies the side of
   the grid cell and FFD3 the position where the ray entered it. */
static void surface_delta(void) NAKED {
    __asm
        ld b,a
        swap a
        and #12
        or #0xc0
        ld l,a
        ld h,#0xb1
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld e,a
        ld a,b
        and #60
        rrca
        add (hl)
        ld d,a
        ldh a,(#0xffda)
        rlca
        rlca
        rlca
        ld b,a
        ldh a,(#0xffd3)
        and #14
        rrca
        or b
        ld b,a
        ldh a,(#0xffb5)
        add #4
        and #248
        add a
        jr nc,47800$
        inc d
47800$:
        or b
        add e
        ld e,a
        jr nc,47801$
        inc d
47801$:
        ld a,c
        jp _read_surface_delta
    __endasm;
}

/* Correct close grid hits against the sidedef before projection. The offline
   table accounts for which edge the ray entered and where it crossed it. */
static void correct_surface(void) NAKED {
    __asm
        ld hl,#0xd400
        ld a,(hl+)
        ld d,(hl)
        ld e,a
        ld a,(#0xd405)
        ldh (#0xffda),a
        call _fetch_surface
        ldh a,(#0xffba)
        and #0xfc
        jp z,_axial_depth
        ld b,a
        ld a,(#0xd403)
        ldh (#0xffd3),a
        ld a,b
        call _surface_delta
        ld b,a
        add a
        add a
        add a
        add a
        sra a
        sra a
        sra a
        sra a
        ldh (#0xffc4),a
        ld a,b
        sra a
        sra a
        sra a
        sra a
        ld hl,#0xd402
        add (hl)
        bit 7,a
        jr z,47802$
        xor a
47802$:
        ld (hl),a
        ret
    __endasm;
}
/* Sample the texture in the original linedef's direction. When the DDA
   crosses its minor axis, recover the other coordinate from the grid edge.
   The cache origin is always a multiple of the 128-unit texture period. */
void paint_platform_lip(uint16_t span) BANKED;
static void draw_floor_span(uint16_t rows) { fill_floor_span(rows); }
static void draw_platform_lip(uint16_t span) { paint_platform_lip(span); }
uint8_t queue_flat_faces(uint8_t palette) BANKED;
static uint8_t keep_flat_edges(uint8_t palette) { return queue_flat_faces(palette); }
void cross_ceiling(uint16_t edges) BANKED;
void finish_ceiling(void) BANKED;
void save_ceiling_deck(void) BANKED;
uint8_t missing_upper_face(void) BANKED;
static void draw_ceiling_span(uint16_t edges) { cross_ceiling(edges); }
static void draw_nearest_ceiling(void) { finish_ceiling(); }
static void save_deck_column(void) { save_ceiling_deck(); }
static uint8_t bare_upper(void) { return missing_upper_face(); }


void paint_panel_rails(uint8_t u) BANKED;
static void draw_panel_rails(uint8_t u) { paint_panel_rails(u); }
static void draw_carpet_riser(void) { paint_flat_step(); }
static void draw_flat_door(uint8_t u) { paint_flat_door(u); }
static void draw_cabinet(uint8_t u) { paint_flat_cabinet(u); }
static void draw_strip(RayHit *hit, uint16_t span) NAKED {
    hit; span;
    __asm
        push bc
        push de
        call _clip_plane_wall
        pop de
        pop bc
        cp b
        jr nc,51430$
        ld b,a
51430$:
_draw_strip_clipped::
        ldh a,(#0xff9d)
        cp c
        jr c,47420$
        ld c,a
47420$:
        ldh a,(#0xff9e)
        cp b
        jr nc,47421$
        ld b,a
47421$:
        ld a,b
        sub c
        ret z
        ret c
        ldh a,(#0xffd5)
        ld (#0xd216),a
        ; Keep pixel coordinates for the outer wall contours before choosing
        ; whole tiles for the textured interior.
        ldh a,(#0xffa1)
        cp c
        jr c,48410$
        ld a,c
        ldh (#0xffa1),a
48410$:
        ld a,c
        ld (#0xd5a6),a
        ldh a,(#0xffa2)
        ; A strip separated by visible floor is a second face. Its foot
        ; cannot replace the projected base of the wall behind the gap.
        or a
        jr z,48412$
        cp c
        jr c,48411$
        cp b
        jr nc,48411$
48412$:
        ld a,b
        ldh (#0xffa2),a
48411$:
        ld a,b
        ld (#0xd5a7),a
        ld a,c
        add #4
        rrca
        rrca
        rrca
        and #31
        ld c,a
        ld a,b
        add #4
        rrca
        rrca
        rrca
        and #31
        ld b,a
        sub c
        jr nz,47464$
        ; A lower portal may have a visible face entirely inside one tile.
        ldh a,(#0xffd5)
        or a
        ret z
        xor a
47464$:
        ldh (#0xffd1),a
        ld a,c
        ldh (#0xffd2),a
        swap a
        add a
        ld b,a
        ld a,#0xd0
        adc #0
        ldh (#0xffcf),a
        ldh a,(#0xffa8)
        add b
        ldh (#0xffce),a
        ld a,d
        or a
        jr nz,47430$
        ld a,(#0xd59c)
        and #127
        ldh (#0xffb8),a
        ld hl,#0xd59e
        ld a,(hl+)
        ldh (#0xffb9),a
        ld a,(hl+)
        ld c,a
        ldh (#0xffba),a
        ld a,(hl)
        ldh (#0xffbb),a
        ld a,#255
        ldh (#0xffde),a
        ld a,c
        and #1
        ld c,a
        ld a,(#0xd59d)
        jp 47405$
47430$:
        ld h,d
        ld l,e
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        inc hl
        inc hl
        ld a,(hl+)
        ldh (#0xffd3),a
        inc hl
        ld a,(hl)
        ldh (#0xffd4),a
        ldh (#0xffda),a
        call _fetch_surface
        ; Keep original source upper pegging and authored face shade at joins.
        push de
        .globl b_apply_source_upper_anchor
        .globl _apply_source_upper_anchor
        ld e,#b_apply_source_upper_anchor
        ld hl,#_apply_source_upper_anchor
        call ___sdcc_bcall_ehl
        pop de
        ; Ordinary flat faces have no horizontal texture phase. Enter the
        ; same distance shader directly after clipping and surface lookup.
        ld hl,#_view_mode
        bit 0,(hl)
        jr z,48900$
        ldh a,(#0xffb8)
        cp #128
        jr nc,48900$
        add #0x60
        ld l,a
        ld h,#0xde
        ld a,(hl)
        or a
        jr z,48900$
        dec a
        ld d,a
        push de
        ld a,d
        call _keep_flat_edges
        pop de
        xor a
        ldh (#0xffd5),a
        ldh a,(#0xffd1)
        or a
        ret z
        ldh a,(#0xffbb)
        ld c,a
        jp 47463$
48900$:
        ldh a,(#0xffba)
        and #1
        ld c,a
        ldh a,(#0xffc0)
        ld b,a
        ld a,c
        or a
        ld a,b
        jr z,47400$
        rrca
47400$:
        and #1
        ld b,a
        ; B = reflection of the coordinate parallel to this linedef.
        ldh a,(#0xffd4)
        cp c
        jr nz,47403$
        ldh a,(#0xffd3)
        bit 0,b
        jr z,47401$
        cpl
        add #17
47401$:
        ld hl,#0xffac
        ld e,c
        ld d,#0
        add hl,de
        add (hl)
        jr 47405$
47403$:
        bit 0,c
        ld a,e
        jr z,47404$
        rlca
        rlca
        and #3
        ld e,a
        ld a,d
        add a
        add a
        or e
47404$:
        swap a
        and #0xf0
        ld hl,#0xffe2
        bit 0,c
        jr z,47416$
        inc hl
47416$:
        add (hl)
        bit 0,b
        jr z,47405$
        add #16
47405$:
        ld hl,#0xffc4
        add (hl)
        ld hl,#0xffba
        bit 1,(hl)
        jr z,47406$
        cpl
        inc a
47406$:
        dec hl
        add (hl)
        add a
        ld e,a
        ldh a,(#0xffb8)
        bit 7,a
        jr nz,47434$
        ld hl,#0xffd5
        ld (hl),#0
        jr 47433$
47434$:
        push af
        ld h,#0xc4
        ld l,a
        ldh a,(#0xffd5)
        or a
        jr nz,47431$
        res 7,l
        jr 47432$
47431$:
        set 6,l
        ld a,(hl)
        ldh (#0xffd5),a
        res 6,l
47432$:
        ld a,(hl)
        ld l,a
        pop af
        ld a,l
47433$:
        jr nc,47417$
        ld hl,#_perf_other_half
        add l
        ld l,a
        jr nc,47418$
        inc h
47418$:
        ld a,(hl)
47417$:
        ld b,a
        ; Texture U increases along the directed face. Mirror the selected
        ; 8x8 pattern if screen-right points down its decreasing coordinate.
        ldh a,(#0xffc0)
        bit 0,c
        jr nz,47407$
        rrca
        cpl
47407$:
        and #1
        add a
        ld hl,#0xffba
        xor (hl)
        and #2
        swap a
        ld d,a
        ; Adjacent columns hitting the same material share the resolved
        ; bank, lookup mode and base page. Each keeps its own U and depth.
        ldh a,(#0xffdd)
        cp b
        jr z,47446$
        ld a,b
        ldh (#0xffdd),a
        add a
        add a
        ld l,a
        ld a,#0xb0
        adc #0
        ld h,a
        ld a,(hl+)
        ldh (#0xffc8),a
        ld a,(hl+)
        or a
        jr z,47447$
        ld (#(0xdf00+_blit_translation-_span_kernel+1)),a
        ld a,#0x18
        ld (#(0xdf00+_blit_dispatch-_span_kernel)),a
        ld a,#(_blit_mapped-_blit_dispatch-2)
        jr 47448$
47447$:
        ld a,#0x12
        ld (#(0xdf00+_blit_dispatch-_span_kernel)),a
        ld a,#0x14
47448$:
        ld (#(0xdf00+_blit_dispatch-_span_kernel+1)),a
        ld a,(hl+)
        ldh (#0xffc6),a
        ld b,a
        ld a,(hl)
        ldh (#0xffc7),a
        bit 4,a
        jr z,47449$
        ld (#0xd5a5),a
        jr 47449$
47446$:
        ldh a,(#0xffc6)
        ld b,a
        ldh a,(#0xffc7)
47449$:
        ld c,a
        ; STEP1 through STEP5 use the resident sub-tile riser contours
        ; on lower sidedefs. Keep their source texture in the interior.
        ldh a,(#0xffdd)
        sub #WAD_STEP1
        cp #(WAD_STEP6-WAD_STEP1)
        jr nc,49895$
        ld a,(#0xd216)
        or a
        jr z,49895$
        ld c,#9
49895$:
        ldh a,(#0xffd1)
        or a
        ld a,c
        jr nz,47465$
        ld hl,#_view_mode
        bit 0,(hl)
        jr z,47473$
        ldh a,(#0xffdd)
        cp #FLAT_CARPET_RISER
        jp z,_draw_carpet_riser
        ld a,c
47473$:
        ; A general flat wall can occupy only part of a tile. Its pixel
        ; interval still needs the deferred compositor when no whole row fits.
        ld hl,#_view_mode
        bit 0,(hl)
        jr nz,47474$
        ; Source texture posts need the same precise mask when their entire
        ; visible height is shorter than a tile. Preserve interactive shaders.
        ld a,c
        and #0x60
        ret nz
        jp 47458$
47474$:
        ld a,c
        and #0x48
        cp #8
        jp z,47456$
        jp 47458$
47465$:
        ld hl,#_view_mode
        bit 0,(hl)
        jp nz,47458$
        ; A textured interior may contain complete rows while its platform
        ; crest still starts inside the preceding tile. Retain that boundary
        ; through the same geometry queue used by the untextured renderer.
        ; Dedicated panel, door, post and band shaders keep their own edges.
        push af
        and #0xe8
        jr nz,48901$
        push bc
        push de
        ld a,c
        or #128
        call _keep_flat_edges
        pop de
        pop bc
        ; An entirely retained face has no complete texture row to blit.
        or a
        jr nz,48901$
        pop af
        ret
48901$:
        pop af
        bit 6,a
        jr z,47438$
        bit 3,a
        jr z,47454$
        ; COMPTILE uses two steel uprights around blue glass. Select the
        ; casing by wall U even when seen at an angle.
        ld a,e
        add #48
        cp #96
        ld a,#0
        jr c,47435$
        ld a,#3
        jr 47435$
47454$:
        ldh a,(#0xffb4)
        cp #48
        ld a,#5
        jr nc,47435$
        ldh a,(#0xffc7)
        and #7
        jr 47435$
47438$:
        bit 3,a
        jr z,47455$
        ; Retain the WAD texture between the two pixel-clipped edge tiles.
        ; COMPTILE, which also uses bit three, took the bit-six path above.
        ld hl,#47456$
        push hl
        ld a,#1
        jr 47435$
47455$:
        bit 5,a
        jr z,47439$
        push af
        ; Keep the hazard band at the lower edge of a visible bulkhead.
        ; A leaf that fills the viewport has its sill below the screen.
        ldh a,(#0xffd1)
        cp #3
        jr c,47440$
        ld hl,#0xffd2
        add (hl)
        cp #14
        jr nc,47440$
        dec a
        swap a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ld (hl),#3
        inc h
        inc h
        ld (hl),#12
        ld hl,#0xffd1
        dec (hl)
47440$:
        pop af
        and #7
        jr 47435$
47439$:
        bit 7,a
        jr z,47435$
        ; E is twice texture U. Match broad metal bands, independently of
        ; their per-tile luminance, at the original panel boundaries.
        ld a,e
        add #64
        and #128
        ld a,#1
        jr z,47435$
        xor a
47435$:
        ; Preserve the material hue on both axes. Computer cabinets and the
        ; gray side of a bulkhead stay neutral when the player turns.
        or d
        ld (#(0xdf00+_blit_color-_span_kernel+1)),a
        ld (#(0xdf00+_blit_reflection_color-_span_kernel+1)),a
        ; ROM texture maps begin on a page. A four-unit grid needs the
        ; top two U bits in the page, an eight-unit grid fits one page.
        ; Extract V in registers. The live game stack can reach CE00 during
        ; setup, so a lookup table there cannot hold stable texture pixels.
        ldh a,(#0xffa9)
        ld c,a
        and #31
        add b
        ld b,a
        ; A portal can have a different material on its upper and lower
        ; wall. Their UV anchor delta also carries the shade-bank change.
        ld hl,#0xffbb
        ldh a,(#0xffd5)
        xor (hl)
        rlca
        ld a,b
        jr nc,47450$
        add #17
47450$:
        ld b,a
        bit 7,c
        jr nz,47436$
        ld a,#0x07              ; RLCA after SWAP gives V >> 3 in bits 0..4
        ld (#(0xdf00+_blit_level-_span_kernel)),a
        ld a,#31
        ld (#(0xdf00+_blit_mask-_span_kernel+1)),a
        ld a,e
        rlca
        rlca
        ld e,a
        and #3
        add b
        ld b,a
        ld a,e
        and #0xe0
        jr 47437$
47436$:
        xor a                   ; NOP leaves V >> 4 in bits 0..3
        ld (#(0xdf00+_blit_level-_span_kernel)),a
        ld a,#15
        ld (#(0xdf00+_blit_mask-_span_kernel+1)),a
        ld a,e
        and #0xf0
47437$:
        ld (#(0xdf00+_blit_column-_span_kernel+1)),a
        ld a,b
        ld (#(0xdf00+_blit_page-_span_kernel+1)),a
        ld hl,#0xffc2
        ldh a,(#0xffd5)
        ld l,#0xbb
        add (hl)
        ld l,#0xc2
        sub (hl)
        add a
        ld hl,#0xffbe
        add (hl)
        ld b,a
        ldh a,(#0xffbf)
        ld (#(0xdf00+_blit_step-_span_kernel+1)),a
        ld c,a
        ; Jump directly into a run of ADD C instructions for the clipped
        ; starting row, avoiding a loop for every tile above the wall.
        ldh a,(#0xffd2)
        cpl
        add #<(47409$+1)
        ld l,a
        ld a,#>(47409$+1)
        adc #255
        ld h,a
        ld a,b
        jp (hl)
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
        add c
47409$:
        ld b,a
        ldh a,(#0xffd1)
        ld c,a
        ld hl,#0xffce
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        jp 0xdf00
        ; Flat walls share the hit, portal clipping and pixel contours above.
        ; Strip texture-only material flags, retaining the interactive panel mask.
47458$:
        ldh a,(#0xffdd)
        cp #FLAT_GREEN_PANEL
        jr z,49794$
        cp #FLAT_TAN_PANEL
        jr z,49794$
        cp #(FLAT_PIER_MATERIAL+1)
        jr z,49794$
        cp #(FLAT_PIER_MATERIAL+2)
        jr nz,49795$
49794$:
        ld a,e
        jp _draw_panel_rails
49795$:
        bit 5,c
        ld a,e
        jp nz,_draw_flat_door
        ldh a,(#0xffdd)
        cp #FLAT_CARPET_RISER
        jp z,_draw_carpet_riser
        ld a,c
        bit 6,a
        jr z,47472$
        bit 3,a
        jr z,47459$
        ld a,e
        jp _draw_cabinet
47472$:
        bit 3,a
        jr z,47459$
        ldh a,(#0xffd1)
        or a
        ld a,c
        jr z,47459$             ; Only deferred pixels; no coarse post fill.
        ld hl,#47456$
        push hl
        ld a,#1
47459$:
        and #0x17
        ld d,a
        ; Per-column material lookups can resolve to the same simple flat
        ; shader. Retain their partial edges after resolving the palette.
        ; Bit seven selects the effective portal-anchor shade below.
        push de
        or #128
        call _keep_flat_edges
        pop de
        ; Bit 7 of the effective vertical anchor is the authored face lighting.
        ld hl,#0xffbb
        ldh a,(#0xffd5)
        xor (hl)
        ld c,a
        ; The support material has a brighter base than its dark surroundings.
        ; Keep that lighting contrast on its untextured faces as well.
        ldh a,(#0xffdd)
        cp #FLAT_PIER_MATERIAL
        jr nz,47463$
        ld b,#FLAT_WALL_LIGHT
        bit 7,c
        jr nz,47460$
        ld b,#FLAT_WALL_HIGHLIGHT
        jr 47460$
47463$:
        ; Queued and coarse foregrounds share the same resolved raw shade.
        ld a,(#0xce0a)
        ld b,a
47460$:
        ldh a,(#0xffd1)
        or a
        ret z                   ; Partial pixels were queued; no full-row fill.
        ld c,a
        ld hl,#0xffce
        ld a,(hl+)
        ld h,(hl)
        ld l,a
47461$:
        ld (hl),b
        inc h
        inc h
        ld (hl),d
        dec h
        dec h
        ld a,l
        add #32
        ld l,a
        jr nc,47462$
        inc h
47462$:
        dec c
        jr nz,47461$
        ret
47456$:
        ; A stair has a horizontal tread above its crest only when that
        ; crest lies below the eye. Higher risers occlude the tread behind.
        ld a,(#0xd5a6)
        ld c,a
        or a
        jr z,47468$
        and #7
        add #124
        ld b,a
        ld a,(#0xc0ba)
        cp c
        jr nc,47457$
        ld a,(#0xd5a7)
        xor c
        and #0xf8
        jr z,47469$
        ld a,b
        add #16
        ld b,a
47457$:
        ld a,c
        call 47466$
        ld (hl),b
        inc h
        inc h
        ld (hl),#1
47468$:
        ld a,(#0xd5a7)
        ld e,a
        and #7
        ret z
        ; When two faces meet above eye height the nearer face covers the
        ; lower boundary. A visible tread instead receives the face shadow.
        ld a,(#0xc0ba)
        cp e
        ret nc
        ld a,c
        xor e
        and #0xf8
        ret z
        ld a,e
        and #7
        cpl
        add #169
        ld b,a
        ld a,e
        call 47466$
        ld (hl),b
        inc h
        inc h
        ld (hl),#65
        ret
47469$:
        ; Both ends are visible in one row. Apply their intersection so
        ; the nearer riser cannot expand to the bottom of the hardware tile.
        ld a,(#0xd5a7)
        and #7
        ld e,a
        ld a,c
        and #7
        jr nz,47470$
        ld a,#168
        sub e
        ld b,a
        ld d,#65
        jr 47471$
47470$:
        add a
        add a
        add a
        add e
        ld e,a
        ld d,#0
        ld hl,#_step_clip
        add hl,de
        ld a,(hl)
        ld b,a
        and #128
        rrca
        or #1
        ld d,a
        res 7,b
47471$:
        ld a,c
        call 47466$
        ld (hl),b
        inc h
        inc h
        ld (hl),d
        ret
47466$:
        and #0xf8
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        ldh a,(#0xffa8)
        add l
        ld l,a
        ld a,h
        add #0xd0
        ld h,a
        ret
    __endasm;
}
static void continue_wall(void) { scan_far_wall(); }
/* Keep a column's banked ray address, projection row and output index in
   registers or fixed scratch. The C hot loop otherwise spills them for each
   of the 20 walls and each foreground portal. */
static void draw_columns(uint8_t probe) NAKED {
    probe;
    __asm
        ; Low and high address bytes occupy parallel 256-sector pages.
        ; This lookup is used repeatedly for each visible portal and wall.
        .macro sector_row
        ld l,a
        ld a,(hl)
        inc h
        ld h,(hl)
        ld l,a
        ldh a,(#0xffb4)
        add l
        ld l,a
        .db 0x30,0x01  ; jr nc past inc h
        inc h
        ; The original height table extends below the LCD to allow downward
        ; views. Translate and clip before comparing any portal or wall.
        ld l,(hl)
        ld h,#0xb2
        ld a,(hl)
        .endm
        ld (#0xce05),a           ; A door probe cannot replace the main ray silhouette.
        or a
        jr z,48077$
        ld a,(#0xd5eb)
        srl a
        ldh (#0xffa8),a
        inc a
        ld (#0xd5ea),a
        xor a
        ldh (#0xffa2),a
        ld a,#112
        ldh (#0xffa1),a
        ld a,#255
        ldh (#0xffc9),a
        ld a,(#0xd5ec)
        jp 48078$
48077$:
        ld a,#20
        ld (#0xd5ea),a
        xor a
        ldh (#0xffa8),a
46800$:
        xor a
        ldh (#0xffa2),a
        ld a,#112
        ldh (#0xffa1),a
        ldh a,(#0xffa8)
        ld e,a
        ld d,#0
        ld hl,#_perf_angle
        add hl,de
        ld a,(#0xd1bc)
        dec a
        ld b,(hl)
        jr z,51020$
        ld e,a
        add hl,de
        ld a,(hl)
        add b
        sra a
        ld b,a
51020$:
        ld a,(#0xc197)
        add b
        ld b,a
        ld a,(#0xd3f0)
        or a
        ld a,b
        jp z,48078$
        .globl b_read_room_span
        .globl _read_room_span
        ld e,#b_read_room_span
        ld hl,#_read_room_span
        call ___sdcc_bcall_ehl
        jp nc,48078$
        or a
        call z,50315$
        ld a,#255
        ldh (#0xffc9),a
        call _poll_frame
        jp 49969$
48078$:
        ldh (#0xffb5),a
        ld a,(#0xd554)
        ; This boolean also clears the working-hit anchor validity bit.
        ld (#0xd414),a
        or a
        jr z,46816$
        call 46820$
        ld a,#255
        ldh (#0xffc9),a
        jr 46817$
46816$:
        call 48576$
        ldh a,(#0xffc9)
        cp #192
        jr nc,46879$
        call _adjacent_wall
        jr c,46817$
46879$:
        call 0xd600
46817$:
        ; A turn can keep the full-resolution window until its first ray
        ; escapes it. Return before publishing a low-resolution intersection.
        ld a,(#0xd3f6)
        or a
        jr z,50920$
        ld a,(#0xd406)
        or a
        jr nz,50921$
        ld a,(#0xd412)
        inc a
        jr z,50920$
50921$:
        ld a,#2
        ld (#0xd3f6),a
        ret
50920$:
        ld a,(#0xd1bc)
        cp #2
        jr c,51023$
        ld a,(#0xd410)
        or a
        jr z,51023$
        ld a,(#0xd409)
        cp #48
        jr nc,51023$
        ld a,(#0xd40e)
        ld l,a
        ld h,#0xd9
        ld b,(hl)
        ld a,(#0xd40f)
        ld l,a
        ld a,(hl)
        cp b
        jr z,51023$
        xor a
        ld (#0xd1bc),a
        ret
51023$:
        ; Restore finite terminal geometry before deriving the visible opening.
        ; The shared reconciler reapplies its exact projection after legacy
        ; close-wall correction, without rebuilding the portal list twice.
        .globl b_finalize_opaque_hit
        .globl _finalize_opaque_hit
        ld e,#b_finalize_opaque_hit
        ld hl,#_finalize_opaque_hit
        call ___sdcc_bcall_ehl
        ld a,(#_geometry_only)
        or a
        jr z,49968$
        ld a,(#0xd406)
        or a
        call nz,_continue_wall
        ld e,#b_geometry_column
        ld hl,#_geometry_column
        call ___sdcc_bcall_ehl
        call _poll_frame
        jp 49969$
49968$:
        ; Long portal columns can span the entire VBlank polling window.
        ; The intersection has been stored and the ROM bank restored here.
        call _poll_frame
        xor a
        ldh (#0xffd6),a
        ldh (#0xffc4),a
        ld a,(#0xd406)
        or a
        jr nz,46829$
        ld a,(#0xd402)
        cp #48
        call c,_correct_surface
46829$:
        ld a,(#0xd1bc)
        srl a
        ld hl,#0xffa8
        add (hl)
        cp #10
        jr c,46801$
        ld b,a
        ld a,#19
        sub b
46801$:
        ld b,a
        ld hl,#_perf_z
        ld a,h
        add b
        ld h,a
        ld a,l
        ldh (#0xffb6),a
        ld a,h
        ldh (#0xffb7),a
        xor a
        ldh (#0xff9d),a
        ld a,#112
        ldh (#0xff9e),a
        ld a,(#0xd412)
        inc a
        jr z,46833$
        dec a
        ld e,a
        ld d,#0
        ld hl,#0xffb6
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        ld a,(hl)
        cp #64
        jr c,46893$
        rrca
        or #128
        ld l,a
        ld h,#0xb2
        ld a,(hl)
46893$:
        ldh (#0xffb4),a
        ldh a,(#0xff9a)
        ld h,#0xdc
        sector_row
        ldh (#0xff9d),a
        ldh a,(#0xff9a)
        ld h,#0xda
        sector_row
        ldh (#0xff9e),a
46833$:
        .globl b_reconcile_plane_crossings
        .globl _reconcile_plane_crossings
        ld e,#b_reconcile_plane_crossings
        ld hl,#_reconcile_plane_crossings
        call ___sdcc_bcall_ehl
        ld a,(#0xc0b0)
        or a
        call nz,46855$
        ld a,#255
        ld (#0xd215),a
        ld a,(#0xd410)
        or a
        jr z,46850$
        ld a,(#_view_mode)
        or a
        jr nz,46850$
        ld a,(#0xd5a3)
        bit 1,a
        call z,_save_deck_column
46850$:
        call _poll_frame
        ld a,(#0xd406)
        or a
        call nz,_continue_wall
        ldh a,(#0xffd6)
        or a
        jr z,46845$
        call 46844$
        jr 46846$
46845$:
        ld a,(#0xd402)
        call 46810$
46846$:
        ld a,(#0xd406)
        cp #1
        ld hl,#8191
        jr z,46802$
        ld l,c
        ld h,#0
        add hl,hl
        add hl,hl
46802$:
        ld d,h
        ld e,l
        ld hl,#0xc1b8
        ldh a,(#0xffa8)
        add a
        add a
        add l
        ld l,a
        jr nc,46803$
        inc h
46803$:
        ld a,e
        ld (hl+),a
        ld a,d
        ld (hl+),a
        ld a,e
        ld (hl+),a
        ld (hl),d
        ld a,(#0xd406)
        cp #1
        jr nz,49793$
        ld a,#56
        ld (#0xd214),a
        jp 46804$
49793$:
        ld a,(#0xd406)
        or a
        jr nz,46818$
        ld a,(#0xd404)
        ld h,#0xdc
        sector_row
        ld (#0xd214),a
        ld c,a
        ld a,(#0xd404)
        ld h,#0xda
        sector_row
        ld b,a
        xor a
        ldh (#0xffd5),a
        ld de,#0xd400
        call _draw_strip
        jr 46804$
46818$:
        ; The coarse marcher can see beyond the fine projection table.
        ; Project its live heights at the retained full distance instead of
        ; enlarging every distant face to the final1020-unit table row.
        .globl b_project_far_wall
        .globl _project_far_wall
        ld e,#b_project_far_wall
        ld hl,#_project_far_wall
        call ___sdcc_bcall_ehl
        ld a,(#0xd5fa)
        ld c,a
        ld a,(#0xd5fb)
        ld b,a
        xor a
        ldh (#0xffd5),a
        ld de,#0
        call _draw_strip
46804$:
        xor a
        ldh (#0xffc4),a
        ld a,(#0xd410)
        or a
        jp z,46806$
46826$:
        ; Original two-sided geometry supplies the same depth to both the
        ; visible plane and its vertical face, regardless of its material.
        ld a,(#0xd409)
        ld e,a
        ld d,#0
        ld hl,#0xffb6
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        ld a,(hl)
        ld hl,#0xd40e
        ld e,(hl)
        inc l
        ld d,(hl)
        call _query_plane_crossing
        or a
        jr z,51410$
        call 46844$
        jr 46848$
51410$:
        ld a,(#0xcec1)
        dec a
        jp z,46831$
        ; The same perpendicular depth must project both the floor and the
        ; riser on a front-facing grid plane. Non-axial portals use the ray.
48892$:
        ld a,(#0xc197)
        and #63
        jr nz,46847$
        ldh (#0xffd6),a
        ld hl,#0xd407
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ld a,(#0xd40c)
        ld b,a
        call _axial_hit_distance
        ldh a,(#0xffd6)
        or a
        jr z,46847$
        call 46844$
        jr 46848$
46847$:
        ld a,(#0xd409)
        call 46810$
46848$:
        ld a,c                  ; Perpendicular distance in four-world-unit bins.
        ld (#0xce03),a
        ; Preserve every ceiling interval, including the exit from a skylight.
        ld hl,#0xd40e
        ld a,(hl+)
        ld e,(hl)
        ld l,a
        ld h,#0xb4
        ld a,(hl)
        ld l,e
        xor (hl)
        bit 1,a
        jr nz,49891$
        bit 1,(hl)
        jr nz,49894$
        ld h,#0xd9
        ld a,(hl)
        ld hl,#0xd40e
        ld l,(hl)
        ld h,#0xd9
        cp (hl)
        jr nz,49891$
49894$:
        ; Flush the pending ceiling behind a nearer raised floor before
        ; drawing its crest. Both sides have the same ceiling here.
        ld a,(#0xd215)
        inc a
        jr z,46830$
        ld a,(#0xd40e)
        ld h,#0xdc
        sector_row
        ld d,a
        ld e,a
        call _draw_ceiling_span
        jr 46830$
49891$:
        ld a,(#0xd40e)
        ld h,#0xdc
        sector_row
        ld c,a
        ld a,(#0xd40f)
        ld h,#0xdc
        sector_row
        ld b,a
        push bc
        ld d,b
        ld e,c
        call _draw_ceiling_span
        pop bc
        ld a,b
        cp c
        jr c,46830$
        jr z,46830$
        push bc
        call _bare_upper
        pop bc
        or a
        jr nz,46830$
        xor a
        ldh (#0xffd5),a
        ld de,#0xd407
        call _draw_strip
46830$:
        ld hl,#0xd40e
        ld a,(hl+)
        ld e,(hl)
        ld l,a
        ld h,#0xd8
        ld a,(hl)
        ld l,e
        cp (hl)
        jp z,46831$
        ld a,e
        ld h,#0xda
        sector_row
        ld c,a
        ld a,(#0xd40e)
        ld h,#0xda
        sector_row
        ld b,a
        push bc
        call 49780$
        pop bc
        ld a,b
        ; The plane pass draws the raised carpet and sludge banks at LCD
        ; pixel height. Keep short risers from overwriting a whole tile.
        sub c
        cp #5
        jr nc,46832$
        ld hl,#0xd40e
        ld a,(hl+)
        ld e,(hl)
        ld h,#0xb4
        ld l,e
        ld d,(hl)
        ld l,a
        ld a,d
        and #0x70
        ld d,a
        ld a,(hl)
        and #0x70
        call 46910$
        jp nz,46831$
46832$:
        ld a,#1
        ldh (#0xffd5),a
        ld de,#0xd407
        ; Only raised portals above the eye need an interior wall contour.
        ld a,(#0xc0ba)
        cp c
        jr c,49670$
        push bc
        call _draw_strip
        pop de
        call _draw_platform_lip
        jr 46831$
49670$:
        call _draw_strip
46831$:
        ld hl,#0xd411
        ld a,(hl)
        or a
        jr z,46806$
        dec (hl)
        ld a,(hl)
        swap a
        cp #0x60
        jr c,49791$
        ld l,a
        ld a,#1
        ld (#0x4000),a
        ld a,l
        sub #0x40
        ld h,#0xbd
49791$:
        add #0x20
        ld l,a
        ld de,#0xd407
        ld b,#9
46827$:
        ld a,(hl+)
        ld (de),a
        inc e
        dec b
        jr nz,46827$
        xor a
        ld (#0x4000),a
        jp 46826$
46806$:
        ld a,(#0xd215)
        inc a
        call nz,_draw_nearest_ceiling
        ldh a,(#0xffa8)
        add #0xb0
        ld l,a
        ld h,#0xd5
        ldh a,(#0xffa1)
        ld (hl),a
        ld a,l
        add #32
        ld l,a
        ldh a,(#0xffa2)
        ld (hl),a
        call _poll_frame
49969$:
        ld a,(#0xd1bc)
        or a
        ret z
        ld hl,#0xffa8
        add (hl)
        ld (hl),a
        ld a,(hl)
        ld hl,#0xd5ea
        cp (hl)
        jp c,46800$
        ret
        ; Project successive material boundaries from near to far. A raised
        ; path covers the lower pool behind it even when a ray crosses it
        ; several times. Keep the depth of the near side of each terrace.
46855$:
        xor a
        ld (#0xd5a8),a
        ld a,#0xa0
        ld (#0xceaf),a
        ld hl,#0xc0c0
        ld a,#14
        ld (#0xc0b1),a
46856$:
        ld a,(#0xc0b1)
        ld e,a
        ld a,(#0xc0b9)
        cp e
        ret z
        ld a,e
        ld (#0xc0b3),a
        ld a,(hl+)
        ld e,a
        ld b,(hl)
        inc l
        ld a,(hl+)
        push hl
        ld c,a
        and #128
        ld d,a
        ld a,(#0xc0bc)
        cp d
        jr nz,49620$
        ; Along this axis, every ray crossing the same grid line has
        ; exactly the same perpendicular distance. Use the actual camera
        ; coordinate to keep a straight floor edge straight on the LCD.
        ld a,c
        add a
        add a
        ld d,a
        ld a,(#0xc0bd)
        sub d
        ld d,a
        ld a,(#0xc0be)
        or a
        ld a,d
        jr nz,49621$
        cpl
        inc a
        jr 49621$
49620$:
        ld d,#0
        ld hl,#0xffb6
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        ld a,(hl)
49621$:
        ; Retained aligned crossings keep their original projection. Finite
        ; source-line events carry the same exact depth as their wall face.
        ld d,a
        ld hl,#0xceaf
        ld c,(hl)
        inc (hl)
        ld l,c
        ld a,(hl)
        or a
        jr nz,51413$
        ld a,d
51413$:
        ld (#0xcec0),a
        cp #64
        jr c,46894$
        rrca
        or #128
        ld l,a
        ld h,#0xb2
        ld a,(hl)
46894$:
        ldh (#0xffb4),a
        ld l,b
        ld h,#0xb4
        ld a,(hl)
        and #0x70
        cp #0x60
        ld a,b
        jr nz,46912$
        ; Looking across liquid, the far bank starts at its raised top.
        ; Retrieve the next sector from the boundary list or its final tail.
        pop hl
        push hl
        ld a,(#0xc0b0)
        add #0xc0
        cp l
        ld a,(#0xc0b2)
        jr z,46911$
        inc hl
        ld a,(hl)
46911$:
        ld l,a
        ld h,#0xb4
        ld c,a
        ld a,(hl)
        and #0x70
        cp #0x10
        ld a,b
        jr nz,46912$
        ld a,c
46912$:
        ld h,#0xda
        sector_row
        ld (#0xc0b4),a
        ; Preserve a native-pixel sample of the *exposed* lower sidedef.
        ; This uses the same crossing and live projection as the wall strips.
        ld a,(#0xd5f7)
        or a
        jr z,49860$
        ld h,#0xb4
        ld l,b
        ld a,(hl)
        and #0x70
        jr z,49861$
        cp #0x30
        jr nz,49860$
49861$:
        pop hl
        push hl
        dec l
        ld a,(hl+)
        ld (#0xd5f6),a
        ld a,(#0xc0b0)
        add #0xc0
        cp l
        ld a,(#0xc0b2)
        jr z,49862$
        inc hl
        ld a,(hl)
49862$:
        ld h,#0xd8
        ld l,a
        ld e,(hl)
        ld l,b
        ld d,a
        ld a,e
        sub (hl)
        jr z,49860$
        jr c,49860$
        cp #4
        jr nc,49860$
        ld h,#0xda
        ld a,d
        sector_row
        ld c,a
        ld a,(#0xc0b4)
        sub c
        jr z,49860$
        cp #6
        jr nc,49860$
        ; A third sample lies behind the earlier two at this resolution.
        ldh a,(#0xffa8)
        add #0xc0
        ld l,a
        ld h,#0xd1
        ld a,(hl)
        or a
        jr z,49863$
        set 5,l
        ld a,(hl)
        or a
        jr nz,49860$
49863$:
        ; Skip the finishing pass and its second layer unless sampled.
        ld a,l
        and #32
        jr nz,49864$
        ld a,(#0xd5f7)
        or #2
        jr 49865$
49864$:
        ld a,#7
49865$:
        ld (#0xd5f7),a
        ld (hl),c
        ld h,#0xd3
        ld a,(#0xd5f6)
        ld (hl),a
49860$:
        push bc
        push de
        push hl
        .globl b_record_plane_crest
        .globl _record_plane_crest
        ld e,#b_record_plane_crest
        ld hl,#_record_plane_crest
        call ___sdcc_bcall_ehl
        pop hl
        pop de
        pop bc
        ld a,(#0xc0b4)
        ; Allow one pixel of depth quantization at a plane boundary. This
        ; keeps the recessed carpet continuous between the center two rays.
        add #5
        srl a
        srl a
        srl a
        ld hl,#0xc0b9
        cp (hl)
        jr nc,46857$
        ld a,(hl)
46857$:
        ld c,a
        ld a,b
        ld (#0xc0b5),a
        call 46859$
        pop hl
        push hl
        call 46868$
        pop hl
        ld a,(#0xc0b0)
        add #0xc0
        cp l
        jp nz,46856$
        ld a,(#0xc0b9)
        ld c,a
        ld a,(#0xc0b2)
        ; A = sector, C = furthest visible row on this plane.
46859$:
        ; Cull horizontal floors at/above the eye before changing their
        ; cursor, ownership, or material. D800 holds signed-height-biased
        ; sector floors; the carry test also handles extreme signed floors.
        ld l,a
        ld h,#0xd8
        ld a,(#0xc2d9)
        xor #128
        sub (hl)
        jr nc,55980$
        add #6
        ret nc
        ret z
55980$:
        ld a,l
        ld (#0xce06),a
        ld h,#0xb4
        ld a,(hl)
        swap a
        and #7
        ld e,a
        ld d,#0
        ld hl,#55981$
        add hl,de
        ld e,(hl)
        ld a,(#0xc0b1)
        sub c
        ret z
        ret c
        ld b,a
        ld a,c
        ld (#0xc0b1),a
        ld a,e
        cp #13
        jr nz,49796$
        ld a,(#_view_mode)
        or a
        jr z,49796$
        ld d,b
        ld e,c
        jp _draw_floor_span
49796$:
        ldh a,(#0xff9f)
        cp e
        ret z
        ld a,c
        swap a
        add a
        ld l,a
        ld a,#0xd2
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ld c,#119
        ld a,e
        cp #30
        jr c,46898$
        sub #30
        ld e,#8
        ld c,a
        jr 46861$
46898$:
        cp #8
        jr nz,46874$
        ld e,#11
        ld c,#1
        ld a,(#_view_mode)
        or a
        jr z,46861$
        ld a,(#0xd5a3)
        and #192
        cp #192
        jr nz,46861$
        ld c,#119
        jr 46861$
46874$:
        cp #11
        jr z,46861$
        ld c,#0
        ; Red paving uses resident tile 1 (ink 2). Palette 4 ink 1 is
        ; neutral gray because the same ramp also carries status digits.
        cp #12
        jr z,46860$
        cp #14
        jr z,46860$
        cp #9
        jr nz,46861$
46860$:
        ld c,#1
46861$:
        ld (hl),e
        dec h
        dec h
        ld (hl),c
        inc h
        inc h
        ld a,l
        add #32
        ld l,a
        jr nc,46862$
        inc h
46862$:
        dec b
        jr nz,46861$
        ret
55981$:
        ; Native paving0..7 to hardware attributes. Semantic red paving2
        ; shares ramp4;4/7 retain the dedicated liquid/carpet dispatch IDs.
        .db 8,9,12,11,30,13,14,31
        ; Draw the partial tile at a dry walkway / sludge boundary. C0B1
        ; clips each farther terrace against the foreground one. Opaque
        ; portal walls are painted afterwards and retain their normal depth.
46868$:
        ; Keep the next crossing behind a dry-to-blue ledge even when
        ; clipping puts both cuts in one map row or hides the inner cut.
        ld a,(#0xd5a8)
        or a
        jr z,49940$
        ld b,a
        xor a
        ld (#0xd5a8),a
        push hl
        ld a,(#0xc0b0)
        add #0xc0
        cp l
        ld a,(#0xc0b2)
        jr z,49941$
        inc hl
        ld a,(hl)
49941$:
        ld l,a
        ld h,#0xb4
        ld a,(hl)
        and #0x70
        cp #0x30
        pop hl
        jr nz,49940$
        push hl
        ldh a,(#0xffa8)
        add #0x5c
        ld l,a
        ld h,#0xd5
        ld (hl),b
        add #20
        ld l,a
        ld a,(#0xc0b4)
        ld (hl),a
        ld (#0xd5a9),a
        pop hl
49940$:
        ld a,(#0xc0ba)
        ld b,a
        ld a,(#0xc0b4)
        cp b
        ret c
        cp #112
        ret nc
        and #7
        ld b,a
        ld a,(#0xc0b4)
        srl a
        srl a
        srl a
        ld c,a
        ld a,(#0xc0b3)
        cp c
        ret c
        ret z
        ld a,(#0xc0b0)
        add #0xc0
        cp l
        ld a,(#0xc0b2)
        jr z,46869$
        inc hl
        ld a,(hl)
46869$:
        ld e,a
        ld h,#0xb4
        ld l,a
        ld a,(hl)
        and #0x70
        ld d,a
        ld a,(#0xc0b5)
        ld l,a
        ld a,(hl)
        and #0x70
        cp #0x10
        jr z,46870$
        cp #0x60
        jp nz,46900$
        ld a,d
        cp #0x10
        ret nz
        ld a,#8
        sub b
        ld b,a
        ld d,#78
        jr 46871$
46870$:
        ld a,d
        cp #0x60
        jr z,49622$
        cp #0x10
        jp z,49211$
        cp #0x50
        jp z,49211$
        ret
49622$:
        ld d,#14
46871$:
        ; Two independent samples per column, one for each facing of the lip.
        ; D1C0..D1F3 is beyond the fourteen visible rows of this back buffer.
        ldh a,(#0xffa8)
        bit 6,d
        jr z,48981$
        add #32
48981$:
        add #0xc0
        ld l,a
        ld h,#0xd1
        ld a,(#0xc0b4)
        ld (hl),a
        and #7
        ret z
        ld a,c
        ld (#0xc0b1),a
        swap a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ; Neighboring exposed waterlines in the same tile row describe the
        ; projected slope. The CGB can mirror one resident diagonal in X/Y.
        ld a,l
        and #31
        jr z,48974$
        inc h
        inc h
        dec l
        ld a,(hl)
        xor d
        and #0x5f
        jr nz,48975$
        dec h
        dec h
        ld a,(hl)
        sub #9
        cp #8
        jr c,48976$
        sub #79
        cp #8
        jr nc,48977$
48976$:
        ld e,a
        sub b
        jr z,48977$
        bit 7,a
        jr z,48978$
        add #2
        jr nc,48979$
        jr 48977$
48978$:
        cp #3
        jr c,48977$
        set 5,d
48979$:
        ld a,e
        add #88
        ld (hl),a
        inc h
        inc h
        ld (hl),d
        dec h
        dec h
        inc l
        ld a,b
        add #88
        jr 48980$
48975$:
        dec h
        dec h
48977$:
        inc l
48974$:
        ld a,b
        add #9
48980$:
        ld (hl),a
        inc h
        inc h
        ld (hl),d
        ret
        ; Mix dry steel (shade 0), deep blue (1) and the raised blue
        ; border (2) in the same hardware tile. Use the true projected Y.
46900$:
        ; From above, the vertical STEP6 face is hidden by the tread.
        ; Paint its exposed nosing at the projected height of the near floor.
        cp #0x40
        jp z,49211$
        cp #0x70
        jp z,49211$
        cp #0x50
        jr nz,49210$
        ld a,d
        cp #0x50
        jp z,49211$
        cp #0x10
        jp z,49211$
        cp #0x40
        jp z,49211$
        cp #0x70
        jp z,49211$
        ld a,#0x50
49210$:
        call 46910$
        ret z
        ld e,a
        ld d,#3
        bit 7,a
        jr z,46901$
        cp #160
        jr nz,49942$
        ld a,(#0xc0b4)
        ld (#0xd5a8),a
49942$:
        ld a,b
        or a
        jr nz,46913$
        ; A reversed cut at the very top has eight outside pixels.
        ; Phase eight would select phase zero of the next diagonal atlas.
        ld a,c
        ld (#0xc0b1),a
        swap a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ld (hl),#2
        ld a,e
        cp #192
        jr nz,46914$
        ld (hl),#0
46914$:
        inc h
        inc h
        ld (hl),#11
        ret
46913$:
        ld a,#8
        sub b
        ld b,a
        ld d,#67
46901$:
        ld a,e
        or #128
        add b
        ld b,a
        ld a,c
        ld (#0xc0b1),a
        swap a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ld a,l
        and #31
        jr z,46909$
        dec l
        inc h
        inc h
        ld a,(hl)
        xor d
        and #0x5f
        dec h
        dec h
        jr nz,46908$
        ld a,(hl)
        xor b
        and #0xe0
        jr nz,46908$
        ; Two successive cuts through the same blue ledge give its slope
        ; in LCD pixels. Mirror the resident wall-edge pattern as needed.
        ld a,(hl)
        and #7
        ld e,a
        ld a,b
        and #7
        sub e
        jr z,46908$
        bit 7,a
        jr z,46905$
        set 5,d
        cpl
        inc a
46905$:
        cp #4
        ld a,#8
        jr c,46906$
        add a
46906$:
        ld c,a
        add b
        ld b,a
        ld a,(hl)
        and #0xe7
        add c
        ld (hl),a
        inc h
        inc h
        ld (hl),d
        dec h
        dec h
46908$:
        inc l
46909$:
        ld (hl),b
        inc h
        inc h
        ld (hl),d
        ret
49211$:
        ld l,e
        ld h,#0xd8
        ld e,(hl)
        ld a,(#0xc0b5)
        ld l,a
        ld a,(hl)
        sub e
        ret z
        ret c
        cp #4
        ret nc
        ld a,c
        ld (#0xc0b1),a
        swap a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ; The near slab extends towards the player. Match its neutral
        ; floor shade on that side of the lip even inside a partial tile.
        ld a,(#0xc0b5)
        push hl
        ld l,a
        ld h,#0xb4
        ld a,(hl)
        and #0x70
        cp #0x70
        pop hl
        ld a,#51
        jr nz,49943$
        ld a,#67
49943$:
        sub b
        ld (hl),a
        inc h
        inc h
        ld (hl),#64
        ret
46910$:
        rrca
        ld e,a
        ld a,d
        swap a
        or e
        ld e,a
        ld d,#0
        ld hl,#46903$
        add hl,de
        ld a,(hl)
        or a
        ret
46903$:
        ; near/far material IDs index this 8 by 8 table. The low
        ; seven bits select an edge family; bit seven flips it in Y.
        .db 0,0,0,64,0,32,0,0
        .db 0,0,0,0,0,0,1,0
        .db 0,0,0,0,0,0,0,0
        .db 192,0,0,0,0,96,0,0
        .db 0,0,0,0,0,0,0,0
        .db 160,0,0,224,0,0,0,0
        .db 0,1,0,0,0,0,0,0
        .db 0,0,0,0,0,0,0,0
        ; B/C are the near and far floor rows. A ledge covers the part of
        ; a more distant sprite below the higher of the two floors. Hits
        ; are visited far to near. Discard farther edges it fully conceals.
49780$:
        ld a,(#0xd1bc)
        cp #2
        jr c,50508$
        ld a,(#0xd40e)
        call 50509$
        jr nz,50510$
        ld a,(#0xd40f)
        call 50509$
        jr z,50508$
50510$:
        xor a
        ld (#0xd1bc),a
50508$:
        ld a,(#0xce05)
        or a
        ret nz
        ld a,b
        cp c
        ret z
        jr c,49787$
        ; At or above eye level the raised face masks every lower sprite row.
        ld a,(#0xc0ba)
        cp c
        jr c,49892$
        jr z,49892$
        ; Projection rounds the shared boundary to an LCD row. Give that
        ; row to the opaque crest and use an exclusive end for sprite ink.
        ld a,c
        or a
        jr z,49790$
        dec c
49790$:
        ld a,#255
        jr 49788$
49892$:
        ; A raised floor below eye level also masks objects standing in a
        ; deeper sector beyond it. Objects supported by the ledge clear it.
        ld a,(#0xd40f)
        jr 49893$
49787$:
        ; Looking down from a ledge, keep sprites whose origin is at or
        ; above its real elevation. Doom uses the front sector floor here.
        ld a,(#0xd40e)
49893$:
        ld l,a
        ld h,#0xd8
        ld a,(hl)
49788$:
        ld (#0xce08),a
        ld a,b
        cp c
        jr c,49789$
        ld a,c
49789$:
        cp #112
        ret nc
        ld c,a
        ld a,(#0xce03)
        ld b,a
        ldh a,(#0xff70)
        push af
        ld a,#7
        ldh (#0xff70),a
        ldh a,(#0xffa8)
        ld e,a
        add #0xc0
        ld l,a
        ld h,#0xd3
        ld d,(hl)
        push hl
        ld a,e
        swap a
        and #0xf0
        add #0x80
        ld l,a
        ; D280 + 16 * col. Columns 8..19 occupy D300 and D3B0.
        ld a,e
        cp #8
        ld h,#0xd2
        jr c,49782$
        inc h
49782$:
        ld a,d
        add a
        add l
        ld l,a
        ld a,(#0xce08)
        inc a
        jr nz,49786$
49783$:
        ld a,d
        or a
        jr z,49784$
        dec l
        ld a,(hl)
        cp c
        jr c,49785$
        dec l
        dec d
        jr 49783$
49785$:
        inc l
49786$:
        ld a,d
        cp #8
        jr c,49784$
        ; At capacity keep the nearer entrance, retaining the tightest far cap.
        dec l
        dec l
        dec d
49784$:
        ld (hl),b
        inc l
        ld (hl),c
        ldh a,(#0xffa8)
        add a
        add a
        add a
        add d
        add #0x40
        ld l,a
        ld h,#0xd5
        ld a,(#0xce08)
        ld (hl),a
        pop hl
        inc d
        ld (hl),d
        ld a,#1
        ld (#0xce04),a
        pop af
        ldh (#0xff70),a
        ret
50509$:
        push de
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,#0xc507
        add hl,de
        pop de
        bit 4,(hl)
        ret
        ; Fetch the canonical ROM ray and retain the original world signs.
48576$:
        ld a,#2
        ld (#0x4000),a
        ldh a,(#0xffb5)
        ld l,a
        ld h,#0xa3
        ld a,(hl)
        ldh (#0xffc0),a
        ldh a,(#0xffc3)
        or a
        jr z,48570$
        ld a,l
        add a
        jr z,48571$
        xor a
        sub l
        ld l,a
48570$:
        ldh a,(#0xffc1)
        ld h,a
        ld a,(hl)
        ldh (#0xff99),a
        inc h
        ld e,(hl)
        inc h
        ld d,(hl)
        jr 48572$
48571$:
        ; Carry still contains the high bit of the original bearing.
        sbc a,a
        and #32
        ld l,a
        ldh a,(#0xffc1)
        sub #0xa0
        add l
        ld l,a
        ld h,#0xa7
        ld a,(hl+)
        ldh (#0xff99),a
        ld a,(hl+)
        ld e,a
        ld d,(hl)
48572$:
        xor a
        ld (#0x4000),a
        ld hl,#0xffb0
        ld a,(hl+)
        ld b,(hl)
        ld c,a
        ret
        ; Reuse exact intersections while the quantized origin and sectors
        ; stay fixed. Only the projection changes as a bearing moves on screen.
46820$:
        ld a,#1
        ld (#0x4000),a
        ldh a,(#0xffb5)
        ld l,a
        ld h,#0xa1
        ld a,(#0xd555)
        cp (hl)
        jp nz,46821$
        inc h
        ld a,(hl)
        swap a
        and #3
        ldh (#0xffc0),a
        ld a,(hl)
        and #1
        ld (#0xd410),a
        ld a,(hl)
        and #14
        ld (#0xd413),a
        ld a,(hl)
        rlca
        and #1
        ld (#0xd411),a
        jr z,46840$
        ld h,#0xb4
        ld de,#0xd420
        .rept 9
        ld a,(hl)
        ld (de),a
        inc e
        inc h
        .endm
46840$:
        ld h,#0xc3
        ld a,(hl)
        ld (#0xd412),a
        call 46822$
        ld de,#0xd400
        ld b,#5
51024$:
        ld a,(hl+)
        ld (de),a
        inc e
        ld a,(hl+)
        ld (de),a
        inc e
        ld a,(hl+)
        ld (de),a
        inc e
        dec b
        jr nz,51024$
        ld a,(hl+)
        ld (de),a
        inc e
        xor a
        ld (#0x4000),a
        ; Restore this bearing’s floor transitions from the pages above MOVERS.
        ldh a,(#0xff70)
        push af
        ld a,#6
        ldh (#0xff70),a
        ldh a,(#0xffb5)
        ld l,a
        ld a,(#0xc0b6)
        ld h,a
        ld a,(hl)
        ld (#0xc0b0),a
        or a
        jr z,46867$
        ld b,a
        inc h
        ld a,(hl)
        ld (#0xc0b2),a
        ld de,#0xc0c0
46863$:
        inc h
        ld a,(hl)
        ld (de),a
        inc e
        dec b
        jr nz,46863$
46867$:
        pop af
        ldh (#0xff70),a
        ret
46821$:
        ld (hl),a
        call 48576$
        call 0xd600
        ldh a,(#0xff70)
        push af
        ld a,#6
        ldh (#0xff70),a
        ldh a,(#0xffb5)
        ld l,a
        ld a,(#0xc0b6)
        ld h,a
        ld a,(#0xc0b0)
        ld (hl),a
        ld b,a
        ld a,(#0xc0b7)
        cp b
        jr c,46865$
        ld a,b
        or a
        jr z,46864$
        ld b,a
        inc h
        ld a,(#0xc0b2)
        ld (hl),a
        ld de,#0xc0c0
46866$:
        inc h
        ld a,(de)
        ld (hl),a
        inc e
        dec b
        jr nz,46866$
46864$:
        pop af
        ldh (#0xff70),a
        ld a,#1
        ld (#0x4000),a
        ld a,(#0xd411)
        or a
        jr z,46828$
        cp #1
        jr nz,46842$
        ld h,#0xb4
        ld de,#0xd420
        ld b,#9
46843$:
        ld a,(de)
        ld (hl),a
        inc e
        inc h
        dec b
        jr nz,46843$
        jr 46828$
46865$:
        pop af
        ldh (#0xff70),a
        ld a,#1
        ld (#0x4000),a
46842$:
        ; Three or more visible crossings exceed the cached stack.
        ld h,#0xa1
        ld (hl),#0
        xor a
        ld (#0x4000),a
        ret
46828$:
        ld h,#0xc3
        ld a,(#0xd412)
        ld (hl),a
        ld h,#0xa2
        ld a,(#0xd413)
        ld c,a
        ld a,(#0xd410)
        or c
        ld c,a
        ld a,(#0xd411)
        rrca
        or c
        ld c,a
        ldh a,(#0xffc0)
        swap a
        or c
        ld (hl),a
        call 46822$
        ld de,#0xd400
        ld b,#5
51025$:
        ld a,(de)
        ld (hl+),a
        inc e
        ld a,(de)
        ld (hl+),a
        inc e
        ld a,(de)
        ld (hl+),a
        inc e
        dec b
        jr nz,51025$
        ld a,(de)
        ld (hl+),a
        inc e
        xor a
        ld (#0x4000),a
        ret
46822$:
        ld a,l
        swap a
        ld h,a
        and #0xf0
        ld l,a
        ld a,h
        and #15
        add #0xa4
        ld h,a
        ret
50315$:
        ld a,(#0xd1bc)
        srl a
        ld hl,#0xffa8
        add (hl)
        cp #10
        jr c,50314$
        cpl
        add #20
50314$:
        ld hl,#_perf_z
        add h
        ld h,a
        ld a,c
        add l
        ld l,a
        jr nc,50316$
        inc h
50316$:
        ld a,(hl)
50304$:
        ld c,a
        call 50312$
        ldh (#0xffb4),a
        ld l,c
        ld h,#0
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        ldh a,(#0xffa8)
        add a
        add a
        ld hl,#0xc1b8
        add l
        ld l,a
        jr nc,50305$
        inc h
50305$:
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ldh a,(#0xff9a)
        ld h,#0xdc
        sector_row
        ld c,a
        ldh a,(#0xff9a)
        ld h,#0xda
        sector_row
        ld b,a
        ldh a,(#0xffa8)
        add #0xb0
        ld l,a
        ld h,#0xd5
        ld (hl),c
        ; B0..C3 and D0..E3 are 32 bytes apart, across a bit boundary.
        ldh a,(#0xffa8)
        add #0xd0
        ld l,a
        ld (hl),b
        ld a,c
        add #4
        rrca
        rrca
        rrca
        and #31
        ld c,a
        ld a,b
        add #4
        rrca
        rrca
        rrca
        and #31
        sub c
        jr c,50308$
        jr z,50308$
        ld e,a
        ld a,c
        swap a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ldh a,(#0xffb4)
        swap a
        and #7
        ld b,a
        ldh a,(#0xffd5)
        add #(DEPTH_TILE_BASE+8)
        sub b
        ld b,a
        ld a,(#0xd5aa)
        ld c,a
        ld a,b
        sub c
        ld b,a
        ldh a,(#0xffd4)
        ld d,a
50307$:
        ld (hl),b
        inc h
        inc h
        ld (hl),d
        dec h
        dec h
        ld a,l
        add #32
        ld l,a
        jr nc,50311$
        inc h
50311$:
        dec e
        jr nz,50307$
        scf
        ret
50308$:
        scf
        ret
        ; A = radial distance. Save texture scale and projected distance index.
46810$:
        ld e,a
        ld d,#0
        ld hl,#0xffb6
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        ld a,(hl)
46844$:
        ld c,a
        ld e,a
        ld d,#0
        ld hl,#_perf_scale
        add hl,de
        push bc
        ld b,(hl)
        inc h
        ld a,(hl)
        ldh (#0xffbf),a
        ld c,a
        ld a,(#0xc0b9)
        cpl
        add #8
        jr z,49500$
        ld e,a
        ld a,b
49501$:
        add c
        dec e
        jr nz,49501$
        ld b,a
49500$:
        ld a,b
        pop bc
        ldh (#0xffbe),a
        inc h
        ld a,(hl)
        ldh (#0xffa9),a
        ld a,c
        call 50312$
        ldh (#0xffb4),a
        ret
        ; Projection bins are exact to 64, then half and quarter resolution.
50312$:
        cp #64
        ret c
        cp #128
        jr nc,50313$
        srl a
        add #32
        ret
50313$:
        srl a
        srl a
        add #64
        ret
    __endasm;
}
void draw_native_columns(uint8_t probe) BANKED { draw_columns(probe); }
