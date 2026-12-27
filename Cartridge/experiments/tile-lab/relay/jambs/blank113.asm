; Cartridge bank 244. Avoid a cross-bank call only if the selected
; Shared Tiles light already matches the live hardware palette.
SECTION "Palette check", ROMX[$75f4], BANK[1]
Palette:
    ld b,a
    ld a,[$c2ff]
    cp 9
    jr nz,.plane
    call Same
    jr z,$7614
    ld e,234
    ld hl,$7146
    jr .send
.plane
    ld e,242
    ld hl,$7eeb
.send
    push bc
    inc sp
    call $3ea7
    inc sp
    nop
PaletteEnd:
    ASSERT @ <= $7614

; Recheck LY right before admission. A timer interrupt may have occurred
; after the prefetch decision. LY 147 no longer grants a zero-tile start.
SECTION "Late entry", ROMX[$76e1], BANK[1]
Admit:
    ldh a,[$ff44]
    sub 144
    jr z,$7709
    cp 2
    jr z,.eight
    jr nc,$7701
    ld a,16
    sub c
    jr nc,$7709
    jr $7701
.eight
    ld a,8
    sub c
    jr nc,$7709
    jr $7701
AdmitEnd:
    ASSERT @ <= $7701

; Both map transfers use the already selected top stack word. The map
; DMA helper reads E without modifying it. Keep the two VRAM banks and
; all object data in the same order.
SECTION "Page transfer", ROMX[$7719], BANK[1]
Maps:
    ld hl,sp+1
    ld e,[hl]
    res 7,e
    xor a
    ldh [$ff4f],a
    ld a,$d0
    call $74e8
    ld a,1
    ldh [$ff4f],a
    ld a,$d2
    call $74e8
    ld hl,sp+4
    ld a,[hl]
    and a
    ld de,$c273
    call nz,$74f8
    xor a
    ldh [$ff4f],a
.refresh
    ld a,$c0
    ldh [$ff92],a
    di
    call $00ab
    ei
    ld hl,sp+2
    ld a,[hl]
    call Palette
    ld hl,sp+1
    ld a,[hl]
    add a
    and 8
    or $87
    jr Flip
Same:
    ldh a,[$ff70]
    ld c,a
    ld a,b
    ldh [$ff70],a
    ld a,[$d218]
    ld d,a
    ld a,c
    ldh [$ff70],a
    ld a,[$c2fb]
    cp d
    ret
SameEnd:
    ASSERT @ <= $7769
SECTION "Original switch", ROMX[$7769], BANK[1]
Flip:
    ldh [$ff40],a
FlipEnd:
    ASSERT @ == $776b
; Last chance to admit an empty transfer. The line latched in B can be
; stale by now. Stay on the original path unless that latch read 147.
SECTION "Boundary", ROMX[$76fe], BANK[1]
Boundary:
    jp Confirm
BoundaryEnd:
    ASSERT @ == $7701
SECTION "Confirm line", ROMX[$7fd9], BANK[1]
Confirm:
    ldh a,[$ff44]
    sub 147
    or c
    jp z,$7709
    jp $7701
ConfirmEnd:
    ASSERT @ <= $8000
