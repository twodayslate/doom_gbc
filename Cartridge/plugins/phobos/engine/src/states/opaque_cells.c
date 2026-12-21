#pragma bank 255
#include "doom.h"
#include "opaque_memory.h"
#include "plane_memory.h"
#include "opaque_cells.inc"
#include "opaque_directions.inc"
/* This MBC5 renderer always selects external SRAM through4000. */
#undef SWITCH_RAM
#define SWITCH_RAM(n) (*(volatile uint8_t *)0x4000u=(n))

/* All arithmetic and ROM staging lives in the renderer's phase scratch.
   The old nested C endpoint clip used97 automatic bytes before multiply
   helpers; a PCM interrupt could then reach the fixed renderer state. */
typedef struct { int16_t nx,ny,c;uint8_t left,right,top,bottom; } OpaqueEdge;
typedef char OpaqueEdgeSize[(sizeof(OpaqueEdge)==10) ? 1 : -1];
typedef char OpaqueArithmeticBound[((uint32_t)OPAQUE_CELL_MAX_PLANE_C+
    (uint32_t)OPAQUE_CELL_MAX_NORMAL_L1*1024u)*1024u<=2147483647UL ? 1 : -1];
typedef char OpaqueFiniteBounds[((uint32_t)OPAQUE_CELL_MAX_NORMAL_L1*1024u*
    (1024u+16u+OPAQUE_CELL_BOUND_BIAS)<=2147483647UL &&
    16u+2u*OPAQUE_CELL_BOUND_BIAS<=OPAQUE_CELL_BOUND_MASK) ? 1 : -1];
typedef char OpaqueAxisCodec[(OPAQUE_CELL_BOUND_BIAS==3u &&
    OPAQUE_CELL_BOUND_MASK==31u) ? 1 : -1];
typedef char OpaqueSavedSize[(OPAQUE_SAVED_FIRST_SIZE+OPAQUE_SAVED_SECOND_SIZE+
    OPAQUE_SAVED_THIRD_SIZE==OPAQUE_SAVED_CAPACITY) ? 1 : -1];
static __at (0xaf00) Rom opaque_directory;
#define DIRECTORY opaque_directory
static __at (0xaf03) Rom opaque_block;
#define BLOCK opaque_block
static __at (0xaf06) Rom opaque_descriptors;
#define DESCRIPTORS opaque_descriptors
static __at (0xaf0c) int32_t opaque_n;
#define N opaque_n
static __at (0xaf10) int32_t opaque_d;
#define D opaque_d
static __at (0xaf14) int32_t opaque_xn;
#define XN opaque_xn
static __at (0xaf18) int32_t opaque_yn;
#define YN opaque_yn
static __at (0xaf1c) int32_t opaque_temp;
#define TEMP opaque_temp
static __at (0xaf20) int32_t opaque_numerator;
#define NUMERATOR opaque_numerator
static __at (0xaf24) int32_t opaque_denominator;
#define DENOMINATOR opaque_denominator
#define EDGE ((OpaqueEdge *)0xaf40u)
static __at (0xaf4a) int16_t opaque_rx;
#define RX opaque_rx
static __at (0xaf4c) int16_t opaque_ry;
#define RY opaque_ry
static __at (0xaf4e) int16_t opaque_dx;
#define DX opaque_dx
static __at (0xaf50) int16_t opaque_dy;
#define DY opaque_dy
static __at (0xd41c) uint16_t opaque_cell;
#define CELL opaque_cell
#define BRIDGE (*(uint8_t *)0xd41eu)
static __at (0xaf54) uint16_t opaque_local;
#define LOCAL opaque_local
static __at (0xaf56) uint16_t opaque_index;
#define INDEX opaque_index
static __at (0xaf58) uint16_t opaque_offset;
#define OFFSET opaque_offset
#define COUNT (*(uint8_t *)0xaf5au)
#define MARKER (*(uint8_t *)0xaf5bu)
#define CANDIDATE_TIE (*(uint8_t *)0xaf5cu)
#define PRIOR (*(uint8_t *)0xd41fu)
#define AXIS (*(uint8_t *)0xaf5du)
static __at (0xaf5e) uint16_t opaque_descriptor;
#define DESCRIPTOR opaque_descriptor
#define ROW (*(uint8_t *)0xaf60u)
#define BYTE (*(uint8_t *)0xaf61u)
#define BIT (*(uint8_t *)0xaf62u)
#define MASK (*(uint8_t *)0xaf63u)
static __at (0xaf64) int16_t opaque_x;
#define X opaque_x
static __at (0xaf66) int16_t opaque_y;
#define Y opaque_y
static __at (0xaf68) uint16_t opaque_saved;
#define SAVED opaque_saved
#define VALUE (*(uint8_t *)0xaf6au)
#define HEADERS ((uint8_t *)0xaf70u)
#define BX (*(uint8_t *)0xaf94u)
#define BY (*(uint8_t *)0xaf95u)
static __at (0xaf96) uint16_t opaque_check_cell;
#define CHECK_CELL opaque_check_cell
static __at (0xaf98) uint16_t opaque_call_cell;
#define CALL_CELL opaque_call_cell
#define CALL_MARKER (*(uint8_t *)0xaf9au)
static __at (0xaf9c) uint16_t opaque_best_radial;
#define BEST_RADIAL opaque_best_radial
#define CALL_COMPLETE (*(uint8_t *)0xaf9fu)
static __at (0xaf6c) int16_t opaque_factor;
#define FACTOR opaque_factor
#undef OPAQUE_OVERLAY_COUNT
static __at (0xaf92) uint16_t opaque_overlay_count;
#define OPAQUE_OVERLAY_COUNT opaque_overlay_count
#define CELL_COMPLETE (*(uint8_t *)0xafa4u)
static __at (0xafa6) uint16_t opaque_candidate_radial;
#define CANDIDATE_RADIAL opaque_candidate_radial
static __at (0xafa8) uint16_t opaque_candidate_depth;
#define CANDIDATE_DEPTH opaque_candidate_depth
static __at (0xafaa) uint16_t opaque_vertex_x;
#define BEST_VERTEX_X opaque_vertex_x
static __at (0xafac) uint16_t opaque_vertex_y;
#define BEST_VERTEX_Y opaque_vertex_y
#define BEST_VERTEX_VALID (*(uint8_t *)0xafaeu)
static __at (0xaf88) uint32_t opaque_hit_reciprocal;
#undef OPAQUE_HIT_RECIPROCAL
#define OPAQUE_HIT_RECIPROCAL opaque_hit_reciprocal

#include "shore_divide.inc"
/* Positive inputs AF20=D, AF24=N*cos1024. Form ceil((D<<19)/AF24)
   without a wide numerator or a generic64-bit divide. The remainder is
   always below2^30 before doubling, so all19 restoring steps fit32 bits.
   Keep the remainder in DEBC across the fraction loop; only the quotient
   needs SRAM. Preserve the final AF28..AF2B remainder for the shared ABI. */
static uint32_t terminal_reciprocal(void) NAKED {
    __asm
        call _shore_divide
        ld hl,#0xaf38
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,(#0xaf28)
        ld c,a
        ld a,(#0xaf29)
        ld b,a
        ld a,(#0xaf2a)
        ld e,a
        ld a,(#0xaf2b)
        ld d,a
        ld a,#19
        ld (#0xaf3c),a
55200$:
        ld hl,#0xaf38
        sla (hl)
        inc hl
        rl (hl)
        inc hl
        rl (hl)
        inc hl
        rl (hl)
        sla c
        rl b
        rl e
        rl d
        ld hl,#0xaf27
        ld a,d
        cp (hl)
        jr c,55204$
        jr nz,55201$
        dec hl
        ld a,e
        cp (hl)
        jr c,55204$
        jr nz,55201$
        dec hl
        ld a,b
        cp (hl)
        jr c,55204$
        jr nz,55201$
        dec hl
        ld a,c
        cp (hl)
        jr c,55204$
55201$:
        ld hl,#0xaf24
        ld a,c
        sub (hl)
        ld c,a
        inc hl
        ld a,b
        sbc (hl)
        ld b,a
        inc hl
        ld a,e
        sbc (hl)
        ld e,a
        inc hl
        ld a,d
        sbc (hl)
        ld d,a
        ld hl,#0xaf38
        inc (hl)
55204$:
        ld a,(#0xaf3c)
        dec a
        ld (#0xaf3c),a
        jr nz,55200$
        ld hl,#0xaf28
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,c
        or b
        or e
        or d
        jr z,55206$
        ld hl,#0xaf38
55205$:
        inc (hl)
        jr nz,55206$
        inc hl
        jr 55205$
55206$:
        ld hl,#0xaf38
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ret
    __endasm;
}

/* Signed32 by signed16, from TEMP and FACTOR. Registers hold the product;
   no automatic frame or nested library multiply reaches the audio stack. */
static int32_t opaque_multiply(void) NAKED {
    __asm
        ; Common wall normals and the radial scale are exact cheap cases.
        ld a,(#0xaf6c)
        ld l,a
        ld a,(#0xaf6d)
        ld h,a
        or l
        jp z,55110$
        ld a,(#0xaf1c)
        ld c,a
        ld a,(#0xaf1d)
        ld b,a
        ld a,(#0xaf1e)
        ld e,a
        ld a,(#0xaf1f)
        ld d,a
        ld a,h
        or a
        jr nz,55101$
        ld a,l
        dec a
        ret z
55101$:
        ld a,h
        cp #255
        jr nz,55102$
        ld a,l
        cp #255
        jp z,55112$
55102$:
        ld a,l
        or a
        jr nz,55105$
        ld a,h
        cp #4
        jr z,55103$
        cp #252
        jr nz,55105$
55103$:
        and #128
        ld (#0xafa2),a
        ld h,#10
55104$:
        sla c
        rl b
        rl e
        rl d
        dec h
        jr nz,55104$
        ld a,(#0xafa2)
        or a
        ret z
        jp 55112$
55105$:
        ld a,d
        or e
        or b
        jr nz,55107$
        ld a,c
        or a
        jr z,55110$
        dec a
        jr z,55109$
        jr 55111$
55107$:
        ld a,d
        and e
        and b
        and c
        inc a
        jr nz,55111$
        call 55109$
        jp 55112$
55109$:
        ld b,h
        ld c,l
        ld a,h
        add a
        sbc a,a
        ld d,a
        ld e,a
        ret
55110$:
        ld bc,#0
        ld de,#0
        ret
55111$:
        ld a,(#0xaf6c)
        ld (#0xafa0),a
        ld a,(#0xaf6d)
        ld (#0xafa1),a
        and #128
        ld (#0xafa2),a
        jr z,55000$
        ld hl,#0xafa0
        xor a
        sub (hl)
        ld (hl+),a
        ld a,#0
        sbc (hl)
        ld (hl),a
55000$:
        ; Skip only guaranteed leading zero multiplier bits. This retains
        ; the exact signed product and the existing no-extra-stack fallback.
        ld a,(#0xafa1)
        or a
        jr nz,55200$
        ld a,(#0xafa0)
        ld c,a
        and #240
        ld a,c
        jr nz,55201$
        swap a
        ld b,#4
        jr 55202$
55201$:
        ld b,#8
55202$:
        ld (#0xafa1),a
        xor a
        ld (#0xafa0),a
        jr 55203$
55200$:
        ; 10/12-bit magnitudes cover camera cosines and larger normals.
        ; Align by bytes/nibbles instead of spending zero Horner steps.
        ld c,a
        cp #4
        jr nc,55210$
        ld a,(#0xafa0)
        rrca
        rrca
        ld l,a
        and #192
        ld (#0xafa0),a
        ld a,l
        and #63
        ld l,a
        ld a,c
        rrca
        rrca
        or l
        ld (#0xafa1),a
        ld b,#10
        jr 55203$
55210$:
        cp #16
        jr nc,55211$
        ld a,(#0xafa0)
        swap a
        ld l,a
        and #240
        ld (#0xafa0),a
        ld a,l
        and #15
        ld l,a
        ld a,c
        swap a
        or l
        ld (#0xafa1),a
        ld b,#12
        jr 55203$
55211$:
        ld b,#16
55203$:
        ld de,#0
        ld hl,#0
55001$:
        add hl,hl
        rl e
        rl d
        ld a,(#0xafa0)
        add a,a
        ld (#0xafa0),a
        ld a,(#0xafa1)
        rla
        ld (#0xafa1),a
        jr nc,55002$
        ld a,(#0xaf1c)
        add l
        ld l,a
        ld a,(#0xaf1d)
        adc h
        ld h,a
        ld a,(#0xaf1e)
        adc e
        ld e,a
        ld a,(#0xaf1f)
        adc d
        ld d,a
55002$:
        dec b
        jr nz,55001$
        ld b,h
        ld c,l
        ld a,(#0xafa2)
        or a
        ret z
55112$:
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
        ld a,#0
        sbc e
        ld e,a
        ld a,#0
        sbc d
        ld d,a
        ret
    __endasm;
}
/* Read the packed identifier explicitly. SDCC's retained-HL optimization
   otherwise starts a word reload at AF5F after the preceding word store. */
static uint16_t opaque_descriptor_id(void) NAKED {
    __asm
        ld a,(#0xaf5e)
        ld c,a
        ld a,(#0xaf5f)
        ld b,a
        ret
    __endasm;
}
/* Normalize a primitive axis to (fixed coordinate-origin)/direction.
   Negating both original N and D is immaterial before the common positive-D
   normalization. Keep the coordinate signed32 for the c=-32768 case. */
static uint8_t axial_finite_intersection(void) NAKED {
    __asm
        ld hl,#0xaf42
        ld a,(hl+)
        or (hl)
        ld a,#1
        ld (#0xaf5b),a
        ld hl,#0xaf40
        jr z,56800$
        ld a,(hl+)
        or (hl)
        jr nz,56808$
        ld a,#2
        ld (#0xaf5b),a
        ld hl,#0xaf42
56800$:
        ld a,(hl+)
        ld c,a
        ld a,(hl)
        or a
        jr nz,56801$
        ld a,c
        cp #1
        jr nz,56808$
        jr 56802$
56801$:
        and c
        inc a
        jr nz,56808$
56802$:
        ld a,(#0xaf44)
        ld c,a
        ld a,(#0xaf45)
        ld b,a
        add a,a
        sbc a,a
        ld e,a
        ld d,a
        bit 7,(hl)
        jr z,56803$
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
        ld a,#0
        sbc e
        ld e,a
        ld a,#0
        sbc d
        ld d,a
56803$:
        ld a,(#0xaf5b)
        cp #1
        ld hl,#0xaf4a
        jr z,56804$
        ld hl,#0xaf4c
56804$:
        ld a,c
        sub (hl)
        ld (#0xaf0c),a
        inc hl
        ld a,b
        sbc (hl)
        ld (#0xaf0d),a
        bit 7,(hl)
        ld b,#0
        jr z,56805$
        dec b
56805$:
        ld a,e
        sbc b
        ld (#0xaf0e),a
        ld a,d
        sbc b
        ld (#0xaf0f),a
        inc hl
        inc hl
        inc hl
        ld a,(hl+)
        ld (#0xaf10),a
        ld a,(hl)
        ld (#0xaf11),a
        add a,a
        sbc a,a
        ld (#0xaf12),a
        ld (#0xaf13),a
        ld a,#1
        ret
56808$:
        xor a
        ld (#0xaf5b),a
        ret
    __endasm;
}
/* MARKER selects primitive X(1) or Y(2). Test its fixed integer coordinate
   against the packed finite bounds, retaining the exact endpoint in VALUE.
   Register-only, with the same call depth as the products this replaces. */
static uint8_t axial_finite_coordinate(void) NAKED {
    __asm
        ld a,(#0xaf44)
        ld e,a
        ld a,(#0xaf45)
        ld d,a
        ld a,(#0xaf5b)
        cp #1
        ld hl,#0xaf41
        jr z,56700$
        ld hl,#0xaf43
56700$:
        bit 7,(hl)
        jr z,56701$
        xor a
        sub e
        ld e,a
        ld a,#0
        sbc d
        ld d,a
56701$:
        ld a,e
        add #3
        ld e,a
        jr nc,56702$
        inc d
56702$:
        ld a,d
        or a
        jr nz,56708$
        ld a,e
        cp #32
        jr nc,56708$
        ld a,(#0xaf5b)
        cp #1
        ld hl,#0xaf46
        jr z,56703$
        ld hl,#0xaf48
56703$:
        ld b,#255
        ld a,(hl+)
        and #31
        cp e
        jr z,56704$
        jr nc,56708$
        jr 56705$
56704$:
        ld b,e
56705$:
        ld a,(hl)
        and #31
        cp e
        jr c,56708$
        jr nz,56706$
        ld b,e
56706$:
        ld a,b
        ld (#0xaf6a),a
        ld a,#1
        ret
56708$:
        xor a
        ret
    __endasm;
}
static uint8_t bits(uint8_t value) NAKED {
    value;
    __asm
        ; Parallel population count, A in/A out. No table or bank call is
        ; needed while ranking a candidate within the cached bitmap.
        ld e,a
        srl a
        and #0x55
        ld d,a
        ld a,e
        sub d
        ld e,a
        and #0x33
        ld d,a
        ld a,e
        rrca
        rrca
        and #0x33
        add d
        ld e,a
        swap a
        add e
        and #15
        ret
    __endasm;
}
static uint8_t *saved_marker(uint16_t index) {
    if (index<OPAQUE_SAVED_FIRST_SIZE) return OPAQUE_SAVED_FIRST+index;
    index-=OPAQUE_SAVED_FIRST_SIZE;
    if (index<OPAQUE_SAVED_SECOND_SIZE) return OPAQUE_SAVED_SECOND+index;
    return OPAQUE_SAVED_THIRD+index-OPAQUE_SAVED_SECOND_SIZE;
}

/* One block contributes eight low header bytes to eight bitmap rows.
   Resolve the destination and sealed-border mask once, rather than doing
   promoted C index arithmetic for each row. SRAM3 is already selected;
   this leaf uses the existing BY/BX/header scratch and no stack storage. */
static void store_opaque_bitmap(void) NAKED {
    __asm
        ld a,(#0xaf95)
        rrca
        rrca
        and #0xc0
        ld e,a
        ld a,(#0xaf94)
        or e
        ld e,a
        ld c,#255
        and #7
        jr nz,56600$
        ld c,#254
56600$:
        cp #7
        jr nz,56601$
        ld c,#127
56601$:
        ld a,(#0xaf95)
        srl a
        srl a
        add #0xa4
        ld d,a
        ld hl,#0xaf70
        ld b,#8
56602$:
        ld a,(hl+)
        inc hl
        and c
        ld (de),a
        ld a,e
        add #8
        ld e,a
        jr nc,56603$
        inc d
56603$:
        dec b
        jr nz,56602$
        ld a,(#0xaf95)
        or a
        jr nz,56605$
        ld a,e
        sub #64
        jr 56606$
56605$:
        cp #7
        ret nz
        ld a,e
        sub #8
56606$:
        ld e,a
        jr nc,56607$
        dec d
56607$:
        xor a
        ld (de),a
        ret
    __endasm;
}

/* Build every prefix and check capacity before stamping any physical byte.
   The row masks already include all finite walls in each candidate cell. */
void mark_opaque_cells(void) BANKED {
    SWITCH_RAM(3);
    OPAQUE_OVERLAY_ACTIVE=0;
    OPAQUE_OVERLAY_COUNT=0;
    memset(OPAQUE_BITMAP,0,512);
    DIRECTORY=opaque_cell_maps[G.mission];
    for (BY=0;BY<8;++BY) {
        Y=(G.cy>>3)+BY;
        if (Y<0 || Y>=G.level.height) continue;
        for (BX=0;BX<8;++BX) {
            X=(G.cx>>3)+BX;
            if (X<0 || X>=G.level.width) continue;
            INDEX=(uint16_t)Y*G.level.width+X;
            copy_rom(&DIRECTORY,3u*INDEX,&BLOCK,sizeof(Rom));
            if (!BLOCK.ptr) continue;
            copy_rom(&BLOCK,0,HEADERS,16);
            store_opaque_bitmap();
        }
    }
    if (!prefix_opaque_overlay()) {
        SWITCH_RAM(0);
        return;
    }
    stamp_opaque_overlay();
    OPAQUE_OVERLAY_ACTIVE=1;
    __asm .globl _opaque_overlay_marked
        _opaque_overlay_marked = .
    __endasm;
    SWITCH_RAM(0);
}
void restore_opaque_cells(void) BANKED {
    SWITCH_RAM(3);
    if (OPAQUE_OVERLAY_ACTIVE) {
        unstamp_opaque_overlay();
        OPAQUE_OVERLAY_ACTIVE=0;
    }
    __asm .globl _opaque_overlay_restored
        _opaque_overlay_restored = .
    __endasm;
    SWITCH_RAM(0);
}

/* SRAM3 is mapped. Recover the actual coarse/optical byte saved before253.
   Four-row prefixes need only8-bit local ranks (at most192). */
static uint8_t original_marker(void) {
    if (!OPAQUE_OVERLAY_ACTIVE || LOCAL>=4096u) return 255;
    ROW=LOCAL>>6;BYTE=(LOCAL&63)>>3;BIT=LOCAL&7;
    MASK=OPAQUE_BITMAP[8u*ROW+BYTE];
    if (!(MASK&(1u<<BIT))) return 255;
    SAVED=OPAQUE_GROUP_PREFIX[ROW>>2]+OPAQUE_ROW_PREFIX[ROW];
    for (VALUE=0;VALUE<BYTE;++VALUE) SAVED+=bits(OPAQUE_BITMAP[8u*ROW+VALUE]);
    SAVED+=bits(MASK&((1u<<BIT)-1u));
    if (SAVED>=OPAQUE_OVERLAY_COUNT) return 255;
    return *saved_marker(SAVED);
}
static uint8_t read_cell(void) {
    CELL_COMPLETE=0;
    LOCAL=CELL-0xa000u;
    if (LOCAL>=4096u) return 0;
    X=G.cx+(LOCAL&63);Y=G.cy+(LOCAL>>6);
    if (X<0 || Y<0 || X>=8u*G.level.width || Y>=8u*G.level.height) return 0;
    RX=(int16_t)G.x-(X<<4);RY=(int16_t)G.y-(Y<<4);
    /* Full resident window. The signed products below stay below2^31:
       |normal|<=540, |origin|<=1024, |direction|<=1024. */
    if (RX< -1024 || RX>1024 || RY< -1024 || RY>1024) return 0;
    DIRECTORY=opaque_cell_maps[G.mission];
    INDEX=(uint16_t)(Y>>3)*G.level.width+(X>>3);
    copy_rom(&DIRECTORY,3u*INDEX,&BLOCK,sizeof(Rom));
    if (!BLOCK.ptr) return 0;
    copy_rom(&BLOCK,2u*(Y&7),HEADERS,2);
    MASK=HEADERS[0];
    if (!(MASK&(1u<<(X&7)))) return 0;
    INDEX=HEADERS[1]+bits(MASK&((1u<<(X&7))-1u));
    copy_rom(&BLOCK,16u+2u*INDEX,&OFFSET,2);
    if (!OFFSET) return 0;
    copy_rom(&BLOCK,OFFSET++,&COUNT,1);
    if (!COUNT || COUNT>OPAQUE_CELL_MAX_EDGES) return 0;
    CELL_COMPLETE=1;
    OPAQUE_WORK_FLAGS|=OPAQUE_TESTED;
    return 1;
}

/* Exact supporting-line intersection in the compiled marcher's phase
   envelope. The compiled origin is at most2 world units from exact G per
   axis; its ideal bearing differs from the rounded1024 direction by <0.71
   world units through the1448-unit limit. A3-unit expanded cell therefore
   contains every possible exact hit along that compiled footprint.
   The importer clips complete finite segments to[-3,19], storing coordinates
   +3 in the low five bits. Expanded clip sides remain integral, so the
   outward-rounded other bounds cannot extend the original finite segment. */
static uint8_t finite_hit(void) {
    /* Primitive axial normals have an exact integral fixed coordinate.
       MARKER is dead after read_cell; retain the kind there rather than
       adding an automatic frame to this interruptible arithmetic path. */
    if (!axial_finite_intersection()) {
        TEMP=EDGE->nx;FACTOR=RX;N=opaque_multiply();
        TEMP=EDGE->ny;FACTOR=RY;N+=opaque_multiply();
        N=(int32_t)EDGE->c-N;
        TEMP=EDGE->nx;FACTOR=DX;D=opaque_multiply();
        TEMP=EDGE->ny;FACTOR=DY;D+=opaque_multiply();
    }
    if (!D || !N || ((N<0)!=(D<0))) return 0;
    if (D<0) { D=-D;N=-N; }
    if (MARKER==1) {
        if (!axial_finite_coordinate()) return 0;
        AXIS=VALUE;
    } else {
        TEMP=N;FACTOR=DX;XN=opaque_multiply();
        TEMP=D;FACTOR=(EDGE->left&31)-OPAQUE_CELL_BOUND_BIAS-RX;NUMERATOR=opaque_multiply();
        if (XN<NUMERATOR) return 0;
        AXIS=XN==NUMERATOR ? EDGE->left&31 : 255;
        FACTOR=(EDGE->right&31)-OPAQUE_CELL_BOUND_BIAS-RX;NUMERATOR=opaque_multiply();
        if (XN>NUMERATOR) return 0;
        if (XN==NUMERATOR) AXIS=EDGE->right&31;
    }
    if (MARKER==2) {
        if (!axial_finite_coordinate()) return 0;
    } else {
        TEMP=N;FACTOR=DY;YN=opaque_multiply();
        TEMP=D;FACTOR=(EDGE->top&31)-OPAQUE_CELL_BOUND_BIAS-RY;NUMERATOR=opaque_multiply();
        if (YN<NUMERATOR) return 0;
        VALUE=YN==NUMERATOR ? EDGE->top&31 : 255;
        FACTOR=(EDGE->bottom&31)-OPAQUE_CELL_BOUND_BIAS-RY;NUMERATOR=opaque_multiply();
        if (YN>NUMERATOR) return 0;
        if (YN==NUMERATOR) VALUE=EDGE->bottom&31;
    }
    TEMP=N;FACTOR=1024;NUMERATOR=opaque_multiply();DENOMINATOR=D;
    TEMP=shore_divide();
    if (TEMP<=0 || TEMP>1448L || (uint16_t)TEMP>BEST_RADIAL) return 0;
    CANDIDATE_TIE=0;
    if ((uint16_t)TEMP==BEST_RADIAL) {
        /* A quantized bearing can land exactly on a shared wall vertex.
           Prefer its incoming room only when both exact products prove
           the identical integral point, never for merely nearby depths. */
        if (!BEST_VERTEX_VALID || AXIS==255 || VALUE==255 ||
            BEST_VERTEX_X!=((uint16_t)X<<4)+AXIS-OPAQUE_CELL_BOUND_BIAS ||
            BEST_VERTEX_Y!=((uint16_t)Y<<4)+VALUE-OPAQUE_CELL_BOUND_BIAS) return 0;
        CANDIDATE_TIE=1;
    }
    CANDIDATE_RADIAL=TEMP;
    TEMP=N;FACTOR=opaque_sin1024[(uint8_t)(*(uint8_t *)0xffb5u-G.yaw+64)];
    XN=NUMERATOR=opaque_multiply();DENOMINATOR=D;
    TEMP=shore_divide();
    if (TEMP<1) TEMP=1;
    if (TEMP>1020) TEMP=1020;
    CANDIDATE_DEPTH=TEMP;
    DESCRIPTOR=(EDGE->left>>5)|((uint16_t)(EDGE->right>>5)<<3)|
        ((uint16_t)(EDGE->top>>5)<<6)|((uint16_t)(EDGE->bottom>>5)<<9);
    /* Geometry remains blocking even if a finish is unsupported. A corrupt
       descriptor cannot certify the cell empty. */
    if (opaque_descriptor_id()>=opaque_descriptor_counts[G.mission]) {
        if (CANDIDATE_TIE) return 0;
        BEST_VERTEX_VALID=0;
        OPAQUE_HIT_STATE=3;BEST_RADIAL=CANDIDATE_RADIAL;return 1;
    }
    DESCRIPTORS=opaque_cell_descriptors[G.mission];
    copy_rom(&DESCRIPTORS,4u*DESCRIPTOR,HEADERS,4);
    if (HEADERS[0]>=G.level.sectors) {
        if (CANDIDATE_TIE) return 0;
        BEST_VERTEX_VALID=0;
        OPAQUE_HIT_STATE=3;BEST_RADIAL=CANDIDATE_RADIAL;return 1;
    }
    if (CANDIDATE_TIE &&
        (HEADERS[0]!=PRIOR || OPAQUE_HIT_OWNER==PRIOR)) return 0;
    /* The perpendicular product is unchanged since the depth division.
       XN's finite-bound product is dead and safely retains its exact bits. */
    DENOMINATOR=XN;NUMERATOR=D;
    OPAQUE_HIT_RECIPROCAL=terminal_reciprocal();
    BEST_RADIAL=CANDIDATE_RADIAL;
    BEST_VERTEX_VALID=AXIS!=255 && VALUE!=255;
    if (BEST_VERTEX_VALID) {
        BEST_VERTEX_X=((uint16_t)X<<4)+AXIS-OPAQUE_CELL_BOUND_BIAS;
        BEST_VERTEX_Y=((uint16_t)Y<<4)+VALUE-OPAQUE_CELL_BOUND_BIAS;
    }
    OPAQUE_HIT_RADIAL=CANDIDATE_RADIAL;
    OPAQUE_HIT_DEPTH=CANDIDATE_DEPTH;
    OPAQUE_HIT_CELL=CELL;
    OPAQUE_HIT_DESCRIPTOR=DESCRIPTOR;
    OPAQUE_HIT_OWNER=HEADERS[0];OPAQUE_HIT_MATERIAL=HEADERS[1];
    if (HEADERS[3]) VALUE=((uint8_t *)0xd900u)[HEADERS[0]];
    else VALUE=((uint8_t *)0xd800u)[HEADERS[0]];
    OPAQUE_HIT_ANCHOR=(HEADERS[2]&128)|((HEADERS[2]+8u*VALUE)&127);
    AXIS=(EDGE->nx<0 ? -EDGE->nx : EDGE->nx)>
         (EDGE->ny<0 ? -EDGE->ny : EDGE->ny);
    OPAQUE_HIT_AXIS=AXIS;
    if (AXIS ? EDGE->nx>0 : EDGE->ny<0) OPAQUE_HIT_AXIS|=2;
    OPAQUE_HIT_STATE=1;
    OPAQUE_HIT_BEARING=*(uint8_t *)0xffb5u;
    return 1;
}
static void check_finite_cell(void) {
    if (!read_cell()) return;
    do {
        copy_rom(&BLOCK,OFFSET,EDGE,sizeof(OpaqueEdge));
        finite_hit();
        OFFSET+=sizeof(OpaqueEdge);
    } while (--COUNT);
}
uint8_t refine_opaque_cell(uint16_t cell) BANKED {
    /* The caller suspends the compiled ROM program and has SRAM0 mapped. */
    BRIDGE=*(uint8_t *)cell;
    PRIOR=*(uint8_t *)0xffefu;
    if (BRIDGE<253) return BRIDGE;
    SWITCH_RAM(3);
    CALL_MARKER=BRIDGE;
    CALL_CELL=cell;
    CELL=CALL_CELL;LOCAL=CELL-0xa000u;
    MARKER=CALL_MARKER==253 ? original_marker() : CALL_MARKER;
    CALL_MARKER=MARKER;
    DX=opaque_sin1024[(uint8_t)(*(uint8_t *)0xffb5u+64)];
    DY=opaque_sin1024[*(uint8_t *)0xffb5u];
    BEST_RADIAL=65535;
    BEST_VERTEX_VALID=0;
    if (!(OPAQUE_WORK_FLAGS&OPAQUE_ORIGIN_CHECKED)) {
        OPAQUE_WORK_FLAGS|=OPAQUE_ORIGIN_CHECKED;
        OPAQUE_HIT_STATE=0;
        CELL=0xa000u+(((G.y>>4)-G.cy)<<6)+(G.x>>4)-G.cx;
        CHECK_CELL=CELL;LOCAL=CELL-0xa000u;
        if (OPAQUE_OVERLAY_ACTIVE && LOCAL<4096u &&
            (OPAQUE_BITMAP[LOCAL>>3]&(1u<<(LOCAL&7)))) check_finite_cell();
    }
    CELL=CALL_CELL;
    CELL_COMPLETE=0;
    if (CALL_MARKER!=254) check_finite_cell();
    CALL_COMPLETE=CELL_COMPLETE;
    if (OPAQUE_HIT_STATE) {
        OPAQUE_WORK_FLAGS|=OPAQUE_PENDING;
        /* Epoch was installed before invoking the kernel. Clearing it here
           makes the exact-hit sidecar uncacheable without touching old bytes. */
        SWITCH_RAM(1);((uint8_t *)0xa100u)[*(uint8_t *)0xffb5u]=0;SWITCH_RAM(0);
        return 255;
    }
    BRIDGE=CALL_MARKER;
    VALUE=CALL_COMPLETE;
    if (BRIDGE==254) { SWITCH_RAM(0);return 254; }
    if (!VALUE) { SWITCH_RAM(0);return BRIDGE<253 ? BRIDGE : 255; }
    SWITCH_RAM(0);
    if (BRIDGE==255 && PRIOR<G.level.sectors && !(((uint8_t *)0xb400u)[PRIOR]&1))
        BRIDGE=PRIOR;
    return BRIDGE<253 ? BRIDGE : 255;
}

/* Called after every native/cached/adjacent ray, before opening clips. The
   exact terminal is a working result; the saved bearing stays invalidated.
   The second call at floor staging restores its exact perpendicular bin
   after the material renderer resets FFD6. */
void finalize_opaque_hit(void) BANKED {
    if (OPAQUE_WORK_FLAGS&OPAQUE_TESTED) *(uint8_t *)0xffc9u=255;
    if (!(OPAQUE_WORK_FLAGS&OPAQUE_PENDING)) return;
    SWITCH_RAM(3);
    if (OPAQUE_HIT_STATE!=1 && OPAQUE_HIT_STATE!=2) {
        OPAQUE_WORK_FLAGS&=~OPAQUE_PENDING;
        SWITCH_RAM(0);return;
    }
    if (OPAQUE_HIT_BEARING!=*(uint8_t *)0xffb5u) {
        OPAQUE_WORK_FLAGS&=~OPAQUE_PENDING;
        SWITCH_RAM(0);return;
    }
    if (OPAQUE_HIT_STATE==1) {
        SWITCH_RAM(0);
        if (!rebuild_opaque_portals()) {
            SWITCH_RAM(3);
            OPAQUE_HIT_STATE=0;
            OPAQUE_WORK_FLAGS&=~OPAQUE_PENDING;
            SWITCH_RAM(0);return;
        }
        SWITCH_RAM(3);
        OPAQUE_HIT_STATE=2;
    }
    /* Reconcile counters reuse AF80..83 after each event collection. An
       idempotent second finalize must rebuild this phase-local threshold. */
    OPAQUE_Q_LIMIT=OPAQUE_HIT_RECIPROCAL;
    /* Legacy material correction runs between the two calls. Reapply the
       source terminal and discard its unrelated grid UV offset as well. */
    *(uint16_t *)0xd400u=OPAQUE_HIT_CELL;
    TEMP=((uint32_t)OPAQUE_HIT_RADIAL+2u)>>2;
    *(uint8_t *)0xd402u=TEMP>255 ? 255 : TEMP;
    *(uint8_t *)0xd404u=OPAQUE_HIT_OWNER;
    *(uint8_t *)0xd405u=OPAQUE_HIT_AXIS&1;
    *(uint8_t *)0xd406u=0;
    *(uint8_t *)0xffc4u=0;
    TEMP=((uint32_t)OPAQUE_HIT_DEPTH+2u)>>2;
    if (TEMP<1) TEMP=1;
    if (TEMP>255) TEMP=255;
    *(uint8_t *)0xffd6u=TEMP;
    *(uint8_t *)PLANE_SOURCE_LOWER_MATERIAL_ADDR=OPAQUE_HIT_MATERIAL;
    *(uint8_t *)PLANE_SOURCE_LOWER_ANCHOR_ADDR=OPAQUE_HIT_ANCHOR;
    *(uint8_t *)PLANE_SOURCE_AXIS_ADDR=OPAQUE_HIT_AXIS;
    *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=0;
    *(uint16_t *)PLANE_SOURCE_ID_ADDR=65535u;
    __asm .globl _opaque_hit_finalized
        _opaque_hit_finalized = .
    __endasm;
    SWITCH_RAM(0);
}
