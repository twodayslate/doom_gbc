#include "doom.h"
/* A flagged ROM pointer addresses the upper MBC5 banks. The weapon
   directory also uses bank byte zero for physical bank 256. Upper-bank
   reads are atomic because the PCM interrupt uses the same ninth bit. */
void copy_rom(const Rom *r, uint16_t off, void *dst, uint16_t n) NONBANKED NAKED {
    r; off; dst; n;
    __asm
        ld h,d
        ld l,e
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,bc
        ld a,e
        or a
        jr z,47210$
        bit 7,h
        jr nz,47210$
        ldh a,(#__current_bank)
        and a
        push af                 ; saved bank, carry clear for normal reads
        ld a,e
        ldh (#__current_bank),a
        ld (#0x2000),a
        jr 47211$
47210$:
        res 7,h
        di
        ldh a,(#__current_bank)
        scf
        push af
        ld a,#1
        ld (#0x3000),a
        ld a,e
        ld (#0x2000),a
47211$:
        ld b,h                  ; memcpy needs BC=source and DE=destination
        ld c,l
        ldhl sp,#4
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        push hl                 ; byte count, popped by memcpy
        call _memcpy
        pop af
        ldh (#__current_bank),a
        ld (#0x2000),a
        jr nc,47212$
        xor a
        ld (#0x3000),a
        ei
47212$:
        pop hl
        add sp,#4
        jp (hl)
    __endasm;
}
/* Each projected switch cell is one ROM index into the patch's native
   tile/attribute pairs. Decode a visible column while its bank is mapped. */
void read_panel_column(const uint8_t *src, uint8_t *dst) NONBANKED NAKED {
    src; dst;
    __asm
        ld a,(#0xd403)
        call _pcm_map_render_bank
        ld a,(#0xd402)
49120$:
        push af
        ld a,(de)
        inc de
        ld l,a
        ld h,#0
        add hl,hl
        ld a,(#0xd400)
        add l
        ld l,a
        ld a,(#0xd401)
        adc h
        ld h,a
        ld a,(hl+)
        ld (bc),a
        inc bc
        ld a,(hl)
        ld (bc),a
        inc bc
        pop af
        dec a
        jr nz,49120$
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret
    __endasm;
}
/* The hot polling trampolines call this only when VBlank has elapsed. */
void poll_controls(void) NONBANKED { poll_controls_banked(); }
/* DE points at a contiguous 8x8 block and BC at its location in the
   64-cell-wide collision window. Each row advances by one cache pitch. */
void copy_cache_block(const uint8_t *block, uint8_t *dst) NONBANKED NAKED {
    block; dst;
    __asm
        ld a,(#0xb1f4)
        call _pcm_map_render_bank
        ld h,d
        ld l,e
        ld d,b
        ld e,c
        call 0xd890
        ldh a,(#__current_bank)
        jp _pcm_restore_render_bank
    __endasm;
}


/* Publish a completed map in VBlank while simulation or the other WRAM
   buffer is active. Renderer critical sections run with interrupts off. */
void finish_frame(void) NONBANKED {
    finish_frame_banked();
}
typedef char PendingBufferOffset[(offsetof(Game, pending_buffer) == 0x18a) ? 1 : -1];
void poll_frame(void) NONBANKED NAKED {
    __asm
        ldh a,(#0xff0f)
        rra
        jr nc,49150$
        push bc
        push de
        push hl
        call _poll_controls
        pop hl
        pop de
        pop bc
49150$:
        ; Most polls have no completed back buffer to submit. Read LY only
        ; when needed, then tail-call the bank-preserving page publisher.
        ld a,(#0xc28a)
        or a
        ret z
        ldh a,(#0xff44)
        ; Leave enough lead time to finish the current column before VBlank.
        sub #132
        cp #15
        ret nc
        jp _finish_frame
    __endasm;
}

/* A holds the ROM bank, DE the byte address; return the packed depth and U correction in A. */
void read_surface_delta(void) NONBANKED NAKED {
    __asm
        call _pcm_map_render_bank
        ld a,(de)
        ld e,a
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ld a,e
        ret
    __endasm;
}

/* An OBJ strip is always 32 bytes. Copy its four-byte groups directly from
   the mapped ROM, then restore the caller's bank before returning. */
void stage_sprite_tiles(const Rom *image, uint16_t slot_count) NONBANKED NAKED {
    image; slot_count;
    __asm
        ld h,d
        ld l,e
        ld a,(hl+)
        call _pcm_map_render_bank
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld e,c
        ld d,#0
        inc de
        inc de
        add hl,de
        ld a,b
        add a
        add a
        add #0xd0
        ld d,a
        ld e,#0
        ld a,c
        add a
        add a
        add a
        ld b,a
        or a
        jr z,48202$
48200$:
        .rept 4
        ld a,(hl+)
        ld (de),a
        inc e
        .endm
        jr nz,48201$
        inc d
48201$:
        dec b
        jr nz,48200$
48202$:
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret
    __endasm;
}


/* BC is the camera cell and DE the incoming ray program. An opaque hit can
   be shared only while the two compiled rays visit identical cells and no
   sky, floor or portal span needs recomputing. Keep each ray's own range/U. */
void adjacent_wall(void) NONBANKED NAKED {
    __asm
        ld a,(#0xd406)
        or a
        ret nz
        ld a,(#0xd410)
        or a
        ret nz
        ld a,(#0xd412)
        inc a
        ret nz
        ld a,(#0xd40b)
        inc a
        ret nz
        ld a,(#0xc0b0)
        or a
        ret nz
        ldh a,(#0xff99)
        call _pcm_map_render_bank
        ld h,d
        ld l,e
        dec hl
        ldh a,(#0xffc9)
        cp (hl)
        jr nc,49301$
        ld hl,#480
        add hl,de
        ld e,a
        ld d,#0
        add hl,de
        ld a,(hl+)
        ld (#0xd402),a
        ld a,(hl)
        ld (#0xd403),a
        scf
49301$:
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret
    __endasm;
}
