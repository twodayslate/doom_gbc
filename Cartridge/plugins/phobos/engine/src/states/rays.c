#pragma bank 255
#include "doom.h"

/* ROM executes each five-byte crossing in place. The handler at D602
   keeps the active program mapped and returns directly to the next crossing.
   Absolute branches inside the copied handler use its WRAM relocation.
   FF98..FFF9 are temporary renderer registers above GBDK's HRAM state. */
extern const uint8_t ray_lookup, ray_kernel_end, ray_material, ray_height;
static void ray_kernel(const uint8_t *program, uint16_t start) NAKED {
    program; start;
    __asm
        jr 46160$
        ; D602 is the sector-change entry in every compiled ray. Place
        ; its first instructions here so ordinary crossings enter directly.
46161$:
        ; Ordinary sector changes preserve both strides and resume directly
        ; at the next compiled step. Only visible crossings need hit data.
        push hl
        ldh (#0xffef),a
        ld a,(hl)
        cp #253
        jr c,46165$
        .db 0xc3
        .dw 0xd600+54400$-_ray_kernel

46160$:
        ld a,e
        ldh (#0xffe6),a
        ld (#(0xd600+46162$-_ray_kernel+1)),a
        ld a,d
        ld (#(0xd600+46162$-_ray_kernel+2)),a
        ld hl,#480
        add hl,de
        ld a,l
        ldh (#0xfff2),a
        ld a,h
        ldh (#0xfff3),a
        ld h,b
        ld l,c
        ldh a,(#0xffc0)
        ld bc,#1
        bit 0,a
        jr z,46163$
        dec bc
        dec bc
46163$:
        ld de,#64
        bit 1,a
        jr z,46164$
        ld de,#-64
46164$:
        xor a
        ld (#0xc0b0),a
        push hl
        ld hl,#0xd410
        ld (hl+),a
        ld (hl+),a
        dec a
        ld (hl+),a
        xor a
        ld (hl),a
        dec a
        ld (#0xd40b),a
        pop hl
        ldh a,(#0xff99)
        call _pcm_map_render_bank
        ldh a,(#0xff9a)
46162$:
        jp 0x4000

46165$:
        ldh (#0xff9c),a
        ld l,a
        ld h,#0xb4
        bit 0,(hl)
        jr z,46166$
        ld a,#255
        .db 0xc3
        .dw 0xd600+46173$-_ray_kernel
46166$:
.globl _ray_material
_ray_material = .
        ; A span ends at any change in paving, dry-floor light or height.
        ; Record the boundary in either direction, including a rise to a
        ; pedestal, so distant floors cannot shade foreground columns.
        push bc
        ldh a,(#0xff9c)
        ld c,a                  ; far sector
        ldh a,(#0xffef)
        ld b,a                  ; near sector
        ld h,#0xb6
        ld l,c
        ld a,(hl)
        ld l,b
        cp (hl)
        jr nz,46184$
        ld h,#0xd8
        ld a,(hl)
        ld l,c
        cp (hl)
46184$:
        pop bc
        jr nz,46186$
        ; HL still points at the far floor.
        .db 0xc3
        .dw 0xd600+49613$-_ray_kernel
46186$:
        ld a,(#0xc0b0)
        cp #45
        jr nc,46180$
        push de
        push bc
        ldhl sp,#6
        .db 0xcd
        .dw 0xd4a0
        ; Keep the crossed grid axis and boundary position along with the
        ; radial distance. Both remain valid when a cached ray moves across
        ; the screen after a turn. The stack still holds the entered cell.
        ldhl sp,#4
        ld a,(hl+)
        ld c,a
        ldh a,(#0xfff9)
        or a
        jr z,49610$
        ld a,c
        and #63
        ld c,a
        ldh a,(#0xffc0)
        and #1
        add c
        or #128
        jr 49611$
49610$:
        ld a,(hl)
        and #15
        add a
        add a
        ld h,a
        ld a,c
        rlca
        rlca
        and #3
        or h
        ld c,a
        ldh a,(#0xffc0)
        rrca
        and #1
        add c
49611$:
        ld c,a
        ld a,(#0xc0b0)
        ld l,a
        add #3
        ld (#0xc0b0),a
        ld a,l
        add #0xc0
        ld l,a
        ld h,#0xc0
        ld (hl),b
        inc l
        ldh a,(#0xffef)
        ld (hl+),a
        ld (hl),c
        ldh a,(#0xff9c)
        ld (#0xc0b2),a
        pop bc
        pop de
46180$:
.globl _ray_height
_ray_height = .
        ld h,#0xd8
        ldh a,(#0xffef)
        ld l,a
        ld a,(hl)
        ldh (#0xfff6),a
        ldh a,(#0xff9c)
        ld l,a
        ldh a,(#0xfff6)
        cp (hl)
        jr c,46178$
        jr nz,46179$
49613$:
        inc h
        ld a,(hl)
        ldh (#0xfff6),a
        ldh a,(#0xffef)
        ld l,a
        ldh a,(#0xfff6)
        cp (hl)
        jr c,46178$
        jr nz,46177$
        ld h,#0xb4
        ld a,(hl)
        ldh (#0xfff6),a
        ldh a,(#0xff9c)
        ld l,a
        ldh a,(#0xfff6)
        xor (hl)
        bit 1,a
        jr nz,49614$
        jr 46167$
46179$:
        inc h
        ld a,(hl)
        ldh (#0xfff6),a
        ldh a,(#0xffef)
        ld l,a
        ldh a,(#0xfff6)
        cp (hl)
        jr c,46178$
46177$:
        ; Keep the plane edge where a lower indoor ceiling ends. It can
        ; occlude the taller room even when this crossing has no wall face.
        .db 0xcd
        .dw 0xd4a0+_ray_recedes-_ray_lookup
        jr c,49614$
49322$:
        ; The room only opens here. No wall is emitted, but preserve the
        ; foreground plane on the first such crossing.
        ld a,(#0xd412)
        inc a
        jr nz,46167$
        push de
        push bc
        ldhl sp,#6
        .db 0xcd
        .dw 0xd4a0
        ld a,b
        .db 0xcd
        .dw 0xd4a0+_ray_opening-_ray_lookup
        pop bc
        pop de
        jr 46167$
46178$:
        ; Both sectors can be individually open and still share no opening.
        ; Compare the live sector heights before accepting another portal.
        .db 0xcd
        .dw 0xd4a0+_ray_overlap-_ray_lookup
        jr c,49614$
        ld a,#255
        .db 0xc3
        .dw 0xd600+46173$-_ray_kernel
49614$:
        ld a,(#0xd411)
        ; Six saved hits fit before the D480 face kernel. Eight more in
        ; cartridge RAM retain the room geometry beyond long runs of steps.
        cp #14
        jr c,46168$
46167$:
        pop hl
        ldh a,(#0xff9c)
        ret

46168$:
        push de
        push bc
        ld a,(#0xd410)
        or a
        jr z,46169$
        ld hl,#0xd411
        ld a,(hl)
        inc (hl)
        swap a
        ld d,#0xd4
        cp #0x60
        jr c,49320$
        ; Additional deep portals use eight slots after the corner lookup
        ; in SRAM 1 BD40..BDBF. The ray program continues from ROM.
        ld e,a
        ld a,#1
        ld (#0x4000),a
        ld a,e
        sub #0x40
        ld d,#0xbd
49320$:
        add #0x20
        ld e,a
        ld hl,#0xd407
        ; Both renderers push the same nine-byte crossing. It fits in
        ; one page, so the source and destination advance without a loop.
        ld b,#3
54410$:
        .rept 3
        ld a,(hl+)
        ld (de),a
        inc e
        .endm
        dec b
        jr nz,54410$
        xor a
        ld (#0x4000),a
46169$:
        ldhl sp,#4
        ld a,(hl+)
        ld (#0xd407),a
        ld a,(hl+)
        ld (#0xd408),a
        .db 0xcd
        .dw 0xd4a0
        ld (#0xd40c),a
        ld a,b
        ld (#0xd409),a
        ld a,c
        ld (#0xd40a),a
        ld a,(#0xd412)
        inc a
        jr nz,46176$
        ld a,b
        .db 0xcd
        .dw 0xd4a0+_ray_opening-_ray_lookup
46176$:
        ldh a,(#0xffef)
        ld (#0xd40e),a
        ldh a,(#0xff9c)
        ld (#0xd40f),a
        ld a,#1
        ld (#0xd410),a
        pop bc
        pop de
        .db 0xc3
        .dw 0xd600+46167$-_ray_kernel

46173$:
        inc a
        inc a
        xor #1
        ld (#0xd406),a
        pop hl
        ld a,l
        ld (#0xd400),a
        ld a,h
        ld (#0xd401),a
        ldhl sp,#0
        .db 0xcd
        .dw 0xd4a0
        ld hl,#0xd405
        ld (hl-),a
        ldh a,(#0xffef)
        ld (hl-),a
        ld (hl),c
        dec l
        ld (hl),b
        ld a,e
        ldh (#0xffc9),a
        inc sp
        inc sp
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret

        ; A raw solid cell can contain an open original-map corner. Only
        ; source-proven misses resume traversal; ordinary solids and the
        ; horizon retain their exact previous terminal behavior.
54400$:
        push bc
        push de
        push hl
        ; The PCM marker still names the compiled ray. Clear it before a
        ; normal banked call, then restore that program before continuing.
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        .globl b_refine_opaque_cell
        .globl _refine_opaque_cell
        ld e,#b_refine_opaque_cell
        ld hl,#_refine_opaque_cell
        call ___sdcc_bcall_ehl
        inc sp
        inc sp
        ld l,a
        ldh a,(#0xff99)
        call _pcm_map_render_bank
        ld a,l
        pop de
        pop bc
        cp #254
        .db 0xd2
        .dw 0xd600+46173$-_ray_kernel
        .db 0xc3
        .dw 0xd600+46165$-_ray_kernel

_ray_lookup::
        ; The opcode at return-PC minus five identifies the crossed axis.
        ; Five-byte instructions have unique low offsets for all 96 steps.
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld b,h
        ld c,l
        ld de,#-5
        add hl,de
        ld a,(hl)
        and #16
        xor #16
        swap a
        ldh (#0xfff9),a
        ldh a,(#0xffe6)
        ld e,a
        ld a,c
        sub e
        ld l,a
        ld h,#0xb5
        ld e,(hl)
        ld d,#0
        ld hl,#0xfff2
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        ld a,(hl+)
        ld b,a
        ld c,(hl)
        ldh a,(#0xfff9)
        ret
        ; Retain the opening at the first change of height. Its near ceiling
        ; and floor hide portions of tall walls deeper in the room.
_ray_opening::
        ld (#0xd412),a
        ldh a,(#0xff9c)
        ld l,a
        ld h,#0xb4
        ld a,(hl)
        swap a
        and #7
        add a
        ld (#0xd413),a
        ret
_ray_overlap::
        push bc
        ldh a,(#0xffef)
        ld l,a
        ld h,#0xd8
        ld b,(hl)               ; front floor
        inc h
        ld c,(hl)               ; front ceiling
        ldh a,(#0xff9c)
        ld l,a
        ld a,b
        cp (hl)                 ; front floor < back ceiling
        jr nc,49615$
        dec h
        ld a,(hl)
        cp c                    ; back floor < front ceiling
49615$:
        pop bc
        ret
_ray_recedes::
        ld h,#0xd9
        ldh a,(#0xffef)
        ld l,a
        ld a,(hl)
        ldh (#0xfff6),a
        ldh a,(#0xff9c)
        ld l,a
        ldh a,(#0xfff6)
        cp (hl)
        ret
_ray_kernel_end::
    __endasm;
}
extern const uint8_t face_kernel_end;
static void face_kernel(void) NAKED {
    __asm
        ; HL = local block reference, C = byte offset of the 16-unit cell.
        ld a,(hl+)
        call _pcm_map_render_bank
        ld a,(hl+)
        add c
        ld e,a
        ld a,(hl)
        adc #0
        ld h,a
        ld l,e
        ld a,(hl+)
        ldh (#0xffb8),a
        ld a,(hl+)
        ldh (#0xffb9),a
        ld a,(hl+)
        ldh (#0xffba),a
        ld a,(hl)
        ldh (#0xffbb),a
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret
_face_kernel_end::
    __endasm;
}
/* Continue past the local cache at 32 world units per step. BC and DE
   hold unsigned 8.8 coordinates on the mission's 64-unit boundary grid.
   All branch offsets stay relative while the map occupies the ROM window. */
extern const uint8_t horizon_kernel_end;
static void horizon_kernel(void) NAKED {
    __asm
        ld hl,#0xd590
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,#1
        ld (#0x4000),a
        ld a,(#0xd59a)
        call _pcm_map_render_bank
47500$:
        ld hl,#0xd598
        ld a,b
        cp (hl)
        jr nc,47505$
        inc l
        ld a,d
        cp (hl)
        jr nc,47505$
        ld a,d
        add a
        ld l,a
        ld h,#0xbe
        ld a,(hl+)
        add b
        ld h,(hl)
        ld l,a
        jr nc,47501$
        inc h
47501$:
        ld a,(hl)
        or a
        jr nz,47504$
47508$:
        ld hl,#0xd594
        ld a,(hl+)
        add c
        ld c,a
        ld a,(hl+)
        adc b
        ld b,a
        ld a,(hl+)
        add e
        ld e,a
        ld a,(hl)
        adc d
        ld d,a
        ld hl,#0xd59b
        inc (hl)
        ld a,(hl)
        cp #56
        jr c,47500$
47505$:
        xor a
        ld (#0x4000),a
        ldh a,(#__current_bank)
        call _pcm_restore_render_bank
        ret
47504$:
        ld l,a
        ld a,(#0xd5a1)
        add #5
        ld h,a
        ld a,(hl)
        or a
        jr z,47509$
        dec a
        push hl
        ld l,a
        ld h,#0xd8
        ld a,(hl)
        inc h
        cp (hl)
        pop hl
        jr c,47508$
47509$:
        ld a,(#0xd404)
        ldh (#0xffdc),a
        ld a,(#0xd5a1)
        ld h,a
        ld a,(hl)
        ld (#0xd59c),a
        bit 7,a
        jr z,47507$
        ld b,d
        ld c,e
47507$:
        srl b
        rr c
        srl b
        rr c
        ld a,c
        ld (#0xd59d),a
        inc h
        ld a,(hl)
        ld (#0xd404),a
        inc h
        ld a,(hl)
        ld (#0xd59e),a
        inc h
        ld a,(hl)
        ld (#0xd59f),a
        inc h
        ld a,(hl)
        ld (#0xd5a0),a
        ld a,#2
        ld (#0xd406),a
        jr 47505$
_horizon_kernel_end::
    __endasm;
}
void install_ray_kernels(void) BANKED {
    /* D800 begins the height pages. Keep the shared hit decoder directly
       after the face reader, in the gap above the eight dynamic BG tiles. */
    memcpy((void *)0xd600, ray_kernel, (uint16_t)&ray_lookup - (uint16_t)ray_kernel);
    memcpy((void *)0xd4a0, &ray_lookup, (uint16_t)&ray_kernel_end - (uint16_t)&ray_lookup);
    /* The diagnostic also needs floor records: shared source-edge repair
       uses their sector chain to resolve a grid-only junction face. Keep
       the same crossing collector in every rendering mode. */
    memcpy((void *)0xdf58, horizon_kernel, (uint16_t)&horizon_kernel_end - (uint16_t)horizon_kernel);
    memcpy((void *)0xd480, face_kernel, (uint16_t)&face_kernel_end - (uint16_t)face_kernel);
}
