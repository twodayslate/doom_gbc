; Intermediate steps, projector bank 115.
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1

; Continue directly after recording support for the near floor.
SECTION "Drop",ROMX[$404b],BANK[1]
Drop:
    ldh a,[bottomY]
    sub d
    jr z,Next
    jr c,Next
    ld e,a
    ldh a,[eye]
    ld c,a
    ld a,b
    sub c
    add 2
    ld c,a
    ld b,d
    ldh a,[topY]
    cp b
    jp nc,DropClip
    ld a,e
    call $480f
Next:
    ldh a,[$ffaf]
    ldh [$ffa4],a
    jp $419f
; The page for heights 20/21 also contains code. Keep all its bytes
; unmodified, and retain the full legacy adjustment for each lookup.
Extended:
    res 6,c
    jp nz,Standard
    ld h,$5e
    ld l,e
    ld a,[hl]
    add c
    ld c,a
    jp Standard
DropEnd:
    ASSERT @ <= $407d

SECTION "Drop dispatch",ROMX[$4012],BANK[1]
Skip:
    jr nc,Next
SkipEnd:

; Skip the second projection when all near heights at least three
; below this crest would put the deck under the last display row.
SECTION "Rise",ROMX[$421e],BANK[1]
Rise:
    ld a,d
    sub $70
    cp 4
    jp nc,Extended
    add $5a
    ld h,a
    ld l,e
    ld a,[hl]
    add c
    ld c,a
    ; Two $40 flags carry into bit 7 only when both tests pass.
    rlca
    jp c,Guard
    res 6,c
Standard:
    ldh a,[$ff9c]
    ld d,a
    ldh a,[topY]
    cp d
    jp nc,$46cd
    ldh a,[eye]
    ld e,a
    ld a,b
    sub e
    ld e,a
    ld l,a
    ld h,$4e
    ld h,[hl]
    srl h
    ldh a,[depth]
    rla
    ld l,a
    ld b,[hl]
    jp $5620
RiseEnd:
    ASSERT @ <= $4250

SECTION "Bucket",ROMX[$4687],BANK[1]
Bucket:
    ldh a,[bottomY]
    cp d
    pop de
    pop bc
    jr c,Hidden
    jr z,Hidden
    ldh a,[$ffa4]
    add $60
    ld l,a
    ld h,$57
    bit 0,[hl]
    jr nz,Wet
    ld a,c
    cp 3
    jr c,.style
    inc h
    cp 7
    jr c,.style
    inc h
.style
    ldh a,[$ffaf]
    ld l,a
    ld c,[hl]
    jp Rise
Wet:
    push bc
    call $47e6
    pop bc
    ldh a,[$ffaf]
    ldh [$ffa4],a
    ld a,c
    cp 5
    jp $4250
DropClip:
    call $4804
    jp Next
    ds $46c5-@,0
Hidden:
    ldh a,[$ffaf]
    ldh [$ffa4],a
    jp $4263
BucketEnd:
    ASSERT @ <= $46cd

SECTION "Guard",ROMX[$4cee],BANK[1]
Guard:
    res 7,c
    ldh a,[$ff9c]
    ld e,a
    ldh a,[topY]
    cp e
    jp nc,$46cd
    jp $5641 ; E = crest, start the wall at the clipped bottom
GuardEnd:
    ASSERT @ <= $4d00
