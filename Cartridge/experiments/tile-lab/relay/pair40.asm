; Preserve the first live pass in the shared renderer's free SRAM3 space.
; The second pass owns the step clips and the final attributes.
; Entry points and the two sets of angular offsets come from wide/live40.
INCLUDE "dispatch.inc"

; The preexisting Exit.output branch targets .left after the strip pass.
.left
    ld e,255
    ld hl,SaveLeft
    jp bcall
ExitEnd:
    ASSERT Exit.output == $425c
    ASSERT @ <= $42c0

SECTION "Join the two passes",ROMX[$7b90],BANK[3]
Blend:
    ld a,3
    ld [$4000],a
    ld hl,$a6c0
    ld de,$c1b8
    ld b,20
.depth
    ld a,[hli]
    ld [de],a
    inc de
    ld a,[hli]
    ld [de],a
    inc de
    inc de
    inc de
    dec b
    jr nz,.depth
    ld hl,$a300
    ld de,$d000
.row
IF EXPANDED
    REPT 4
        call HighJoin
    ENDR
ELSE
    ; Most cells agree. Only enter the hash lookup on a disagreement.
    REPT 10
        ld a,[de]
        cp [hl]
        call nz,.match
        inc l
        inc e
    ENDR
    ld a,e
    and 31
    cp 20
    jr nz,.row
ENDC
    ld a,e
    add 12
    ld l,a
    ld e,a
    jr nc,.same
    inc h
    inc d
.same
    bit 0,d
    jr z,.row
    ld a,e
    cp $c0
    jr c,.row
    xor a
    ld [$4000],a
    ret

IF EXPANDED
; The extra 6 KiB table is in an upper MBC5 bank. The projector's existing
; WRAM installer also copies this small thunk. Restore ROMX and interrupts
; between five-cell groups, even when every tile in a row is a join.
    PUSHS
SECTION "High join source",ROMX[$7280],BANK[4]
HighSource:
LOAD "High join dispatch",WRAMX[$df80],BANK[2]
HighJoin:
    di
    ld a,250
    ld [$2000],a
    ld a,1
    ld [$3000],a
    call Group
    xor a
    ld [$3000],a
    ld a,255
    ld [$2000],a
    ei
    ret
HighJoinEnd:
ENDL
HighSourceEnd:
    ASSERT HighJoinEnd <= $dfc0

SECTION "High dictionary join",ROMX[$6200],BANK[5]
Group:
    REPT 5
        ld a,[de]
        cp [hl]
        call nz,.match
        inc l
        inc e
    ENDR
    ret
ENDC
.match
    ld c,a
    ld b,[hl]
    REPT ROTATIONS
        rlca
    ENDR
    xor b
    add a
    push hl
    ld l,a
IF EXPANDED
    ld a,c
    xor b
    and 7
    or $68
    ld h,a
ELSE
    ld h,$7d
ENDC
    ld a,[hli]
    cp b
    jr nz,.miss
    ld a,[hl]
    cp c
    jr nz,.miss
    ; The hash only predicts a candidate. Check all four bytes before
    ; publishing a tile. A collision safely retains the second pass.
IF EXPANDED
    ld a,h
    add 8
    ld h,a
ELSE
    inc h
ENDC
    dec l
    ld a,d
    sub $2b
    ld b,a
    ld c,e
    ld a,[bc]
    cp [hl]
    jr nz,.miss
    inc l
    set 1,d
    ld a,[de]
    cp [hl]
    jr nz,.different
IF EXPANDED
    set 3,h
ELSE
    inc h
ENDC
    ld a,[hld]
    ld [de],a
    res 1,d
    ld a,[hl]
    ld [de],a
    jr .miss
.different
    res 1,d
.miss
    pop hl
    ret

IF EXPANDED
GroupEnd:
    ASSERT @ <= $6800
    POPS
ENDC
SaveLeft:
    ld a,3
    ld [$4000],a
    ld hl,$d000
    ld de,$a300
    call .plane
    ld hl,$d200
    ld de,$a500
    call .plane
    ld hl,$c1b8
    ld de,$a6c0
    ld b,20
.z
    ld a,[hli]
    ld [de],a
    inc e
    ld a,[hli]
    ld [de],a
    inc e
    inc hl
    inc hl
    dec b
    jr nz,.z
    xor a
    ld [$4000],a
    ret
.plane
    ld b,14
.row
    REPT 20
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ld a,l
    add 12
    ld e,a
    ld l,a
    jr nc,.same
    inc d
    inc h
.same
    dec b
    jr nz,.row
    ret
BlendEnd:
    ASSERT @ <= $7d00
