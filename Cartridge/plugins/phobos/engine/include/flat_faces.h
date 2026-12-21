#ifndef FLAT_FACES_H
#define FLAT_FACES_H
/* Forty deferred edge tiles shared by all native columns. Six parallel 40-byte fields
   occupy only hidden map columns 22..31, rows 1..12, in the active WRAM
   page. Row zero is the flat-step continuity cache; row 13 holds POST_WIDTH.
   Visible-map scans and atlas ownership skip columns 20..31. Map DMA also
   uploads these hidden entries, but SCX/SCY=0 keeps them outside the visible
   viewport. The textured ceiling-deck cache uses D3E0..D3ED, beyond the maps,
   so short textured walls can also use this queue. No PCM, actor, or
   fixed-WRAM scratch is borrowed. */
#define FLAT_FACE_SLOTS 40
/* SRAM1: checkpoint ends A00A, 32 four-byte barrel fuses end A08F,
   and ray epochs start A100. Lists are rebuilt with the current WRAM page.
   Allocation is ordered; at capacity the flat path can compact dead slots
   or donate a proved materialized coarse fragment, retaining at least two
   commands per other active column. Saved-only and textured fragments do
   not donate. A full pool can conservatively lose boundary refinement. */
#define FLAT_FACE_HEADS ((uint8_t *)0xa090u)
#define FLAT_FACE_LINKS ((uint8_t *)0xa0a4u)
#define FLAT_FACE_COUNT (*(uint8_t *)0xa0ccu) /* low6 count; bit7 capacity fallback */
#define FLAT_FACE_PAGE (*(uint8_t *)0xa0cdu) /* owner WRAM page2/3 */
#define FLAT_FACE_WRITER ((uint8_t *)0xa0ceu) /* top,bottom,col,width,depth; top255 none */
#define FLAT_FACE_NONE 255
#ifdef FLAT_FACE_LISTS
/* MBC RAMB is write-only. Every caller supplies its audited return bank:
   native queue/wall/lip code uses0; fine/compositor code uses3. */
static uint8_t flat_face_first(uint8_t col,uint8_t restore) {
    if (col>=20) return FLAT_FACE_NONE;
    SWITCH_RAM(1);
    uint8_t slot=FLAT_FACE_PAGE==(SVBK_REG&7) ? FLAT_FACE_HEADS[col] : FLAT_FACE_NONE;
    SWITCH_RAM(restore);
    return slot;
}
static uint8_t flat_face_next(uint8_t slot,uint8_t restore) {
    SWITCH_RAM(1);
    uint8_t next=FLAT_FACE_PAGE==(SVBK_REG&7) ? FLAT_FACE_LINKS[slot] : FLAT_FACE_NONE;
    SWITCH_RAM(restore);
    return next>slot ? next : FLAT_FACE_NONE;
}
#endif
#define FLAT_FACE_COARSE 64 /* shape byte: this row belongs to the acknowledged plain coarse fill */
#define FLAT_FACE_OVERFLOW 128
#define FLAT_FACE_CONSUMED 64
#define FLAT_FACE_CONFLICT 32
#define FLAT_FACE_CURRENT_BG 16
#define FLAT_FACE_EMPTY 255
/* After source-plane compaction, fine floors record the rows which are in
   front of each deferred face, independently for its left/right four pixels.
   SRAM3 AAC0..AB0F is consumed before actor native-pixel staging reuses it. */
#define FLAT_FACE_FLOOR_MASKS ((uint8_t *)0xaac0u)
/* Slot zero's style uses seven bits. Its spare high bit also tells the
   presenter that geometry needs composition even with hardware-only actors. */
#define FLAT_FACE_PENDING (*(uint8_t *)0xd136u)
#ifdef FLAT_FACE_FIELDS
static const uint8_t flat_face_offsets[] = {
    0,1,2,3,4,5,6,7,8,9,32,33,34,35,36,37,38,39,40,41,
    64,65,66,67,68,69,70,71,72,73,96,97,98,99,100,101,102,103,104,105
};
static const uint16_t flat_face_deltas[] = {0,0x80,0x100,0x200,0x280,0x300};
/* Native fastcall: slot inA, field inE, pointer returned inBC. Most queue
   walks retain field0 once, then address its parallel fields directly. */
static uint8_t *flat_face_field(uint8_t slot,uint8_t field) NAKED {
    slot;field;
    __asm
        ld c,a
        ld b,#0
        ld hl,#_flat_face_offsets
        add hl,bc
        ld a,(hl)
        add #0x36
        ld c,a
        ld b,#0xd0
        ld a,e
        or a
        ret z
        ld d,#0
        ld hl,#_flat_face_deltas
        add hl,de
        add hl,de
        ld a,(hl+)
        add c
        ld c,a
        ld a,(hl)
        adc b
        ld b,a
        ret
    __endasm;
}
#endif
#if defined(FLAT_FACE_LISTS) && defined(FLAT_FACE_FIELDS)
/* Every wall visits the real span clip before its material writer. A short
   queued wall acknowledges that visit. An unqueued writer invalidates old
   restoration lineage in every touched hardware cell, even if its exact
   interval was disjoint. Thus a matching coarse shader is never, by itself,
   proof that the current pixels came from a retained face. */
static void flush_flat_face_writer(uint8_t restore) {
    SWITCH_RAM(1);
    uint8_t top=FLAT_FACE_WRITER[0],bottom=FLAT_FACE_WRITER[1];
    uint8_t col=FLAT_FACE_WRITER[2],width=FLAT_FACE_WRITER[3];
    uint8_t owner=FLAT_FACE_PAGE;
    if (owner!=(SVBK_REG&7)) { SWITCH_RAM(restore);return; }
    FLAT_FACE_WRITER[0]=FLAT_FACE_NONE;
    SWITCH_RAM(restore);
    if (top==FLAT_FACE_NONE) return;
    for (uint8_t x=col;x<20 && x<col+width;++x) {
        for (uint8_t slot=flat_face_first(x,restore);slot<FLAT_FACE_SLOTS;
             slot=flat_face_next(slot,restore)) {
            uint8_t record=*flat_face_field(slot,0),row=record&15;
            if (!(record&(FLAT_FACE_CONFLICT|FLAT_FACE_CONSUMED|FLAT_FACE_CURRENT_BG)) &&
                row>=top/8 && row<(bottom+7u)/8)
                *flat_face_field(slot,0)=record|FLAT_FACE_CONFLICT;
        }
    }
}
#endif
void paint_flat_faces(void) BANKED;
uint8_t flat_faces_active(void) BANKED;
void reset_flat_faces(void) BANKED;
/* Returns the remaining complete texture rows after preserving queued edges. */
uint8_t queue_flat_faces(uint8_t palette) BANKED;
void clip_flat_face_span(uint16_t span) BANKED;
void clip_flat_faces_to_planes(uint8_t col,uint16_t high_scale) BANKED;
#endif
