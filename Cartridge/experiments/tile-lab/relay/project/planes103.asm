DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF far EQU $ffaf
DEF column EQU $ffa8
DEF edgeY EQU $ff9c
DEF shutter EQU $c1b1
DEF TestFloor EQU $4201

; Input A is the signed difference between a sector level and eye height.
; Carry means the difference was negative. Use the same rounded 40 x 128
; projection as the normal ceiling and floor paths.
MACRO Project
    jr nc,:+
    xor a
:
    cp 40
    jr nc,.high
.valid
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld \1,[hl]
ENDM

; A lower far ceiling produces the larger screen Y. Test it before
; calculating the other edge. A moving shutter must test both edges.
SECTION "Lower path",ROMX[$41ec],BANK[1]
Choose:
    jp c,Lower
ChooseEnd:
SECTION "Test far ceiling",ROMX[$4c60],BANK[1]
Lower:
    ld d,a
    ld a,[shutter]
    inc a
    jp nz,$41ef
    ldh a,[eye]
    ld h,a
    ld a,d
    sub h
    Project d
    ldh a,[topY]
    cp d
    jp c,Sky
    ld l,e
    ld h,$d8
    jp FloorPair
.high
    ld a,39
    jr .valid
LowerEnd:
    ASSERT @ <= $4c90

SECTION "Visible far ceiling",ROMX[$4665],BANK[1]
Both:
    ; D = projected far ceiling, B = near height.
    ldh a,[eye]
    ld h,a
    ld a,b
    sub h
    Project b
    ldh a,[topY]
    cp b
    jp nc,FarOnly
    jp NearVisible
.high
    ld a,39
    jr .valid
BothEnd:
    ASSERT @ <= $4687

SECTION "Upper surface paint",ROMX[$4d2a],BANK[1]
FarOnly:
    ld b,d
    ld c,7
    call $487b
    jp TestFloor
NearVisible:
    push de
    ld c,0
    call $487b
    pop de
    ld b,d
    ld c,7
    call $4877
    jp TestFloor
FarOnlyEnd:
    ASSERT @ <= $4d45

; B = support height, D = projected band. C is free for the page switch.
MACRO Clip
    ldh a,[depth]
    or $80
    ld l,a
    ld h,$58
    ld e,[hl]
    ldh a,[$ff70]
    ld c,a
    ld a,7
    ldh [$ff70],a
    ldh a,[column]
    add $c0
    ld l,a
    ld h,$d3
    ld a,[hl]
    cp 8
    jr nc,.full
    inc [hl]
    ld h,a
    ld a,l
    add a
    add a
    add a
    add h
    add $40
    ld h,$d5
    ld l,a
    ld [hl],b
    add a
    ld l,a
    ld a,$d2
    adc 0
    ld h,a
    ld [hl],e
    inc l
    ld a,d
    add a
    add a
    ld [hl],a
    ld a,1
    ld [$ce04],a
.full
    ld a,c
    ldh [$ff70],a
ENDM

; No floor paint or ramp address is needed for an occluded drop.
; Its edge remains relevant to sprites and must still be recorded.
SECTION "Descending floor",ROMX[$4000],BANK[1]
Drop:
    ldh a,[eye]
    ld h,a
    ld a,b
    sub h
    Project a
    cp 28
    jr nc,.next
    ld d,a
    Clip
    ldh a,[topY]
    cp d
    jr c,.in
    ld d,a
.in
    ldh a,[bottomY]
    sub d
    jr c,.next
    jr z,.next
    ld e,a
    ldh a,[eye]
    ld h,a
    ld a,b
    sub h
    add 2
    ld c,a
    ld b,d
    ld a,e
    call $480f
.next
    ldh a,[far]
    ldh [near],a
    jp $419f
.high
    ld a,39
    jr .valid
DropEnd:
    ASSERT @ <= $407d

SECTION "Floor difference",ROMX[$4214],BANK[1]
Change:
    jp c,Drop
    ld c,a
    ldh a,[eye]
    ld d,a
    jp Rise
ChangeEnd:
    ASSERT @ <= $421e

SECTION "Upper edge",ROMX[$4c9c],BANK[1]
Rise:
    ld a,[hl]
    ld e,a
    sub d
    Project a
    cp 28
    jp nc,$46c5
    ldh [edgeY],a
    ld d,a
    push bc
    ld b,e
    push hl
    Clip
    pop hl
    jp $4687
.high
    ld a,39
    jr .valid
RiseEnd:
    ASSERT @ <= $4d00
; Keep the depth and sector fetch in place. A relative branch is cheaper
; than a conditional absolute jump to the nearby floor change.
SECTION "Ray crossings",ROMX[$419f],BANK[1]
Record:
    ldh a,[$ffa5]
    ld l,a
    ld h,$d7
    ld e,[hl]
    inc l
    inc l
    inc l
    ld a,[hl]
    ldh [far],a
    ld c,a
    cp 253
    jr nc,TerminalSector
    ld a,l
    inc a
    ldh [$ffa5],a
    ldh a,[$ffab]
    ld h,a
    ld l,e
    ld a,[hl]
    ldh [depth],a
    ldh a,[near]
    ld e,a
    ld l,a
    ld h,$d9
    ld b,[hl]
    ld l,c
    ld a,[hl]
    ld l,e
    cp b
    jr nz,Choose
    dec h
FloorPair:
    ld b,[hl]
    ld l,c
    ld a,[hl]
    sub b
    jr nz,Change
    ld a,l
    ldh [near],a
    jr Record
TerminalSector:
    dec l
    ld a,[hld]
    ldh [$ffa7],a
    ld a,[hl]
    ldh [$ffa6],a
    ldh a,[$ffab]
    ld h,a
    ld l,e
    ld a,[hl]
    ldh [depth],a
    ld a,c
    jp $426f
RecordEnd:
    ASSERT @ <= $41ec

; If both sectors are sky, there is no visible seam to split.
SECTION "Continuous sky",ROMX[$407d],BANK[1]
Sky:
    ld h,$49
    ld l,e
    ld a,[hl]
    inc a
    jp nz,Both
    ld l,c
    ld a,[hl]
    inc a
    jp nz,Both
    ld b,d
    ld c,0
    ldh a,[topY]
    call $487b
    jp TestFloor
SkyEnd:
    ASSERT @ <= $4098
