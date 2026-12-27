; Link these fragments into the indicated v110 banks. The ROM0 helper
; must fit exactly between the boot DMA source and the RET at $00f0.
DEF pending EQU $c28a
DEF finish EQU $15ee
DEF bankcall EQU $3ea7
DEF ly EQU $ff44
DEF svbk EQU $ff70

SECTION "Between rays",ROM0[$00e0]
    ld a,[pending]
    and a
    jr z,NextRay
    ldh a,[ly]
    cp 0 ; grid line
    call nc,finish
NextRay:
    ASSERT @ == $ed
    ; Both successors select their own SRAM before using it.
    jp $40ac
    ASSERT @ == $f0

; Bank 238. The old camera helper also loaded the argument for music.
; Restore that load here. Clear both input latches with the same zero,
; preserving the timer interrupt exclusion around the second store.
SECTION "After camera",ROMX[$761c],BANK[1]
Camera:
    call CameraCheck
    ld hl,sp+7
    ld a,[hl]
    push af
    inc sp
    ld e,255
    ld hl,$67c2
    call bankcall
    inc sp
    xor a
    ld [$c26d],a
    di
    ld [$cd6a],a
    ei
    jr $7679
    ASSERT @ == $7638
SECTION "Shared only",ROMX[$7fec],BANK[1]
CameraCheck:
    ld a,[$c2ff]
    cp 9
    jp z,$00f1 ; v106 late scanline check, also used during simulation
    jp finish
    ASSERT @ == $7ff7

; Bank 234. Poll input normally, then bound admission to cache lookup.
SECTION "Before lookup",ROMX[$41dc],BANK[1]
Lookup:
    call $15f6
    ld a,[pending]
    and a
    ret z
    ldh a,[ly]
Admit:
    cp 0
    ret c
    jp finish
LookupEnd:
    ASSERT @ <= $4200

; Bank 20. Flush before live fallback, long floor setup, or tile packing.
SECTION "Live",ROMX[$407c],BANK[1]
Live:
    call finish
    ld e,232
    ld hl,$7e9c
    jp bankcall
LiveEnd:
SECTION "Grid entry control",ROMX[$4090],BANK[1]
GridOff:
    call finish
    ld a,[$c196]
    jp $4003
GridOffEnd:
SECTION "Floor setup",ROMX[$412e],BANK[1]
    call finish
    ld e,234
    call PrepFloor
    ASSERT @ == $4136
SECTION "Before packing",ROMX[$41a3],BANK[1]
GridEnd:
    ld a,[pending]
    and a
    call nz,finish
AfterGridUpload:
    ld a,1
    ret
PrepFloor:
    ld hl,$7345
    jp bankcall
FloorEnd:
    ASSERT @ <= $4200

; Bank 255. The decoder in WRAM restores the ROM bank and enables
; interrupts at row boundaries. BC and DE carry the input and output
; cursors. Replay the row advance and its carry for the caller.
SECTION "Primary rows",ROMX[$7d28],BANK[1]
Row:
    ld a,[pending]
    and a
    jr z,Advance
    ldh a,[ly]
RowLimit:
    cp 0
    jr c,Advance
    push bc
    push de
    call finish
AfterRowUpload:
    pop de
    pop bc
Advance:
    ld a,e
    add 12
    ret
RowsDone:
    ld a,[pending]
    and a
    call nz,finish
AfterRowsUpload:
    ld a,1
    ret
; Cache hits have just written the sprite directory to SRAM bank 3.
; A pending presentation can switch SRAM, so restore it before copying.
Hit:
    ld a,[pending]
    and a
    jr z,Resume
    ldh a,[ly]
HitLimit:
    cp 0
    jr c,Resume
    call finish
AfterHitUpload:
    ld a,3
    ld [$4000],a
Resume:
    ldh a,[svbk]
    push af
    jp $7c09
HitEnd:
    ASSERT @ <= $7e00
