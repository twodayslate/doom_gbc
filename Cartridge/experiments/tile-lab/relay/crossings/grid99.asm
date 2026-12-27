; Link into the v98 secondary grid bank (115). Addresses shared with
; gameplay and the column probes stay fixed.
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF axis EQU $ffa6
DEF offset EQU $ffa7
DEF column EQU $ffa8
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF far EQU $ffaf
DEF direction EQU $ffc0
DEF edgeY EQU $ff9c

; Corrected height is two projected rows per page. The carry
; of RRA selects the low bit of the table index in RLA.
MACRO Project
    ldh a,[eye]
    ld d,a
    ld a,b
    sub d
    IF \1
        ld c,a
        inc c
        inc c
    ENDC
    jr nc,.pos\@
    xor a
.pos\@
    cp 40
    jr c,.ok\@
    ld a,39
.ok\@
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld a,[hl]
ENDM

; Record a candidate ledge before retiring the near floor. DE are
; temporaries. For rises the caller has already saved the near floor,
; so C can preserve the WRAM bank. Drops need C for the floor ramp.
MACRO Record
    ld d,a
    ldh a,[depth]
    or $80
    ld l,a
    ld h,$58
    ld e,[hl]
    ldh a,[$ff70]
    IF \1
        ld c,a
    ELSE
        push af
    ENDC
    ld a,7
    ldh [$ff70],a
    ldh a,[column]
    add $c0
    ld l,a
    ld h,$d3
    ld a,[hl]
    cp 8
    jr nc,.full\@
    inc [hl]
    ; Each group of eight floors starts at D540+8*x. C0+x
    ; already has bit 7 set. Its three shifts discard the bias.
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
.full\@
    IF \1
        ld a,c
    ELSE
        pop af
    ENDC
    ldh [$ff70],a
ENDM

SECTION "Drop",ROMX[$4000],BANK[1]
Drop:
    Project 1
    cp 28
    jr nc,.next
    Record 0
    ld a,d
    call $4803
.next
    ldh a,[far]
    ldh [near],a
    jp $419f
DropEnd:
    ASSERT @ <= $4098

; Move the rise projection to the former sky texture tail. Retain
; the height-change entry at $4214 and its rise counter at $421b.
SECTION "Rise branch",ROMX[$421b],BANK[1]
Branch:
    jp Rise
BranchEnd:

SECTION "Rise",ROMX[$4c9c],BANK[1]
Rise:
    Project 0
    cp 28
    jp nc,$46c4
    ldh [edgeY],a
    push hl
    Record 1
    pop hl
    jp $4687
RiseEnd:
    ASSERT @ <= $4d00

; The column number remains live in C. Reading a page-aligned material
; through DE leaves H at D4 for the pointer, texture and orientation.
; The phase helper at $4508 changes A/B but leaves C and HL intact.
SECTION "Publish",ROMX[$446e],BANK[1]
Publish:
    ldh a,[column]
    ld c,a
    add a
    or $80
    ld l,a
    ld h,$d4
    ldh a,[outLo]
    ld [hli],a
    ldh a,[outHi]
    ld [hl],a
    ldh a,[axis]
    and a
    ld d,$7e
    ldh a,[direction]
    jr z,.x
    inc d
    rrca
.x
    rrca
    ldh a,[near]
    jr nc,.front
    or $80
.front
    ld e,a
    ld a,c
    add $a8
    ld l,a
    ld a,[de]
    ld [hl],a
    ld a,c
    or $c0
    ld l,a
    ldh a,[far]
    inc a
    jr nz,.partial
    ldh a,[edgeY]
    ld [hl],a
    set 5,l
    ldh a,[axis]
    swap a
    rrca
    ld b,a
    ldh a,[depth]
    or b
    ld [hl],a
    jr .distance
.partial
    call $4508
    ld [hl],a
    set 5,l
    ld [hl],0
.distance
    ldh a,[depth]
    add a
    ld l,a
    ld h,$69
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld a,c
    add a
    add a
    add $b8
    ld l,a
    ld a,$c1
    adc 0
    ld h,a
    ld a,e
    ld [hli],a
    ld a,d
    ld [hli],a
    ld a,e
    ld [hli],a
    ld [hl],d
    ld a,c
    inc a
    ldh [column],a
    cp 20
    jp c,$40ac
    jp $4503
PublishEnd:
    ASSERT @ <= $44ee

; When no shutter is moving, a lower far ceiling with the same sky
; material consumes the combined span. Project once and enter the sky
; copy with a known source material. Otherwise keep both ceiling tests.
SECTION "Sky crossing",ROMX[$4c69],BANK[1]
SkyTest:
    ld h,$49
    ld a,[hl]
    inc a
    jr nz,.split
    ld l,c
    ld a,[hl]
    inc a
    jr nz,.split
    ld a,[$c1b1]
    inc a
    jr nz,.split
    ld h,$d9
    call KnownSky
    jp $4201
.split
    ld h,$d9
    ld l,e
    call $485b
    call $48bf
    jp $4201
SkyTestEnd:
    ASSERT @ <= $4c90

SECTION "Single sky",ROMX[$4665],BANK[1]
KnownSky:
    ldh a,[eye]
    ld b,a
    ld a,[hl]
    sub b
    jr nc,.positive
    xor a
.positive
    cp 40
    jr c,.row
    ld a,39
.row
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld a,[hl]
    ld b,a
    ldh a,[topY]
    cp b
    ret nc
    jp SkyBounds
KnownSkyEnd:
    ASSERT @ <= $4687

SECTION "Sky bounds",ROMX[$4d2a],BANK[1]
SkyBounds:
    ld e,a
    ldh a,[bottomY]
    cp b
    jr nc,.visible
    cp e
    ret c
    ret z
    ld b,a
.visible
    ld a,b
    ldh [topY],a
    sub e
    ld b,a
    ldh a,[outLo]
    add e
    ld c,a
    ldh a,[outHi]
    adc 0
    ld d,a
    jp $4740
SkyBoundsEnd:
    ASSERT @ <= $4d80
