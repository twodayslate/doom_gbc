; The grid rasterizer emits a private $A7xx..$A9xx post or a $B4xx..$BBxx
; wall-cache slot. A slot represents a complete unbroken wall. Only a
; private post can have a marked row, so test the address first and skip
; the WRAM flag on hits. Keep the SRAM bank register address in DE except
; across the existing marked-row call.
DEF Rows EQU $473b
MACRO COLUMN
    ld a,[$d4a8+x]
    ld l,a
    ld h,$4d
    ld b,[hl]
    ld hl,$d480+2*x
    ld a,[hli]
    ld h,[hl]
    ld l,a
    bit 4,h
    jr nz,.slot{d:x}
    ld a,3
    ld [de],a
    ld a,[$d6d4+x]
    cp 28
    jr nc,.plain{d:x}
    ld de,$d000+x
    call Rows
    ld de,$4000
    jp .finish{d:x}
.slot{d:x}
    ld a,1
    ld [de],a
.plain{d:x}
    FOR y,14
        IF y==10
            set 5,b
        ENDC
        ld a,[hli]
        swap a
        or [hl]
        IF (x==9 && y==1) || (x==18 && y==3)
            inc hl
        ELIF y<13
            inc l
        ENDC
        ld c,a
        ld a,[bc]
        ld [$d000+32*y+x],a
        IF y>=8
            ld [$d200+32*y+x],a
        ENDC
    ENDR
.finish{d:x}
ENDM

SECTION "Grid pack", ROMX[$4100], BANK[1]
Pack:
    ld de,$4000
    FOR x,7
        COLUMN
    ENDR
    jp Eighth
PackEnd:
    ASSERT @ <= Rows

; Preserve all of Rows, including the absolute destinations of joins.
SECTION "Eighth post", ROMX[$4b85], BANK[1]
Eighth:
    DEF x = 7
    COLUMN
    jp PackB
EighthEnd:
    ASSERT @ <= $4cd8

SECTION "Middle", ROMX[$5c00], BANK[1]
PackB:
    FOR x,8,12
        COLUMN
    ENDR
    jp PackC
PackBEnd:
    ASSERT @ <= $6000

SECTION "Middle right", ROMX[$7000], BANK[1]
PackC:
    FOR x,12,16
        COLUMN
    ENDR
    jp PackD
PackCEnd:
    ASSERT @ <= $7400

SECTION "Right", ROMX[$7c00], BANK[1]
PackD:
    FOR x,16,20
        COLUMN
    ENDR
    xor a
    ld [de],a
    ret
PackDEnd:
    ASSERT @ <= $8000
