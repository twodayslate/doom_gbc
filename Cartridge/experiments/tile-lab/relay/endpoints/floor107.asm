DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF edgeY EQU $ff9c
DEF near EQU $ffa4
DEF far EQU $ffaf
DEF eye EQU $ffa2
DEF column EQU $ffa8
DEF depth EQU $ffa3
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa

; L holds 2*depth + height parity after the projection lookup. Inject
; bit 7 as the support distance table bias while dropping that parity.
MACRO Clip
    ld a,l
    scf
    rra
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
    ld a,$69
    adc a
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

SECTION "Descending support",ROMX[$401a],BANK[1]
Drop:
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
    ; The original offscreen branch still lands on this instruction.
    ds $4072-@,0
.next
    ASSERT @ == $4072
DropEnd:

SECTION "Ascending support",ROMX[$4cba],BANK[1]
Rise:
    Clip
    pop hl
    jp $4687
RiseEnd:
    ASSERT @ <= $4cfb

; The caller at $4687 already rejected bottomY <= edgeY. A fractional
; sliver can only be recovered when topY < edgeY and the new bottom
; equals edgeY, so there is no need to save and compare the old bottom.
SECTION "Crest bounds",ROMX[$422c],BANK[1]
Face:
    push bc
    call $47e6
    pop bc
    ldh a,[far]
    ldh [near],a
    ldh a,[edgeY]
    ld b,a
    ldh a,[topY]
    cp b
    jp c,Visible
    ld b,a
    jr z,.equal
    ld a,c
    and $38
    ld c,a
.equal
    ldh a,[bottomY]
    sub b
    jr z,$4263
    jr c,$4263
    jp Solid
FaceEnd:
    ASSERT @ <= $424f

SECTION "Dry face",ROMX[$5620],BANK[1]
Visible:
    ldh a,[bottomY]
    sub b
    jp c,$4263
    jr nz,Solid
    ld a,c
    and $38
    or 6
    ld c,a
    ld a,1
    jr Emit
Solid:
    ld e,a
    ld a,b
    ldh [bottomY],a
    ld a,e
    cp 1
    jr nz,Emit
    ld a,c
    and 7
    jr z,.one
    ld a,c
    or 7
    ld c,a
.one
    ld a,1
Emit:
    ld e,b
    ld b,a
    ldh a,[column]
    add $d4
    ld l,a
    ld h,$d6
    ld [hl],e
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    ld [hli],a
    dec b
    jr z,.finish
    and $38
    dec b
    jr z,.toe
    srl b
    jr nc,.even
    ld [hli],a
    jr z,.toe
.even
    srl b
    jr nc,.group
    ld [hli],a
    ld [hli],a
    jr z,.toe
.group
    ld [hli],a
    ld [hli],a
    ld [hli],a
    ld [hli],a
    dec b
    jr nz,.group
.toe
    or 5
    ld [hl],a
.finish
    ; E remains the first row and the new bottom in both paths.
    ldh a,[topY]
    cp e
    jp c,$419f
    jp $411d
VisibleEnd:
    ASSERT @ <= $5690
