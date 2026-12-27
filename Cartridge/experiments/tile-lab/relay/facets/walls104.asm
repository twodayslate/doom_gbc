DEF eye EQU $ffa2
DEF publish EQU $446e
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF depth EQU $ffa3
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
; Terminal-only dispatch. Both callers preserve D = floor minus eye and
; E = first available row through the floor fill. At entry A is the signed
; length and C is the material. The general surface brush is unchanged.
SECTION "Final paint",ROMX[$4d00],BANK[1]
Finish:
    jp z,publish
    jp c,publish
    ld b,a
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    cp $10
    jp nc,Tail
.plain
    call $47b3
    ldh a,[bottomY]
    ldh [topY],a
    ld c,a
    dec c
    sub e
    jp Trim
FinishEnd:
    ASSERT @ <= $4d2a

; Projected row zero means no trim. Clip the even row against
; [B, C), keeping its odd partner inside the exposed wall.
MACRO Stripe
    and a
    jr z,\1
    ld d,a
    and $fe
    cp b
    jr c,\1
    cp c
    jr nc,\1
    ld l,a
    ldh a,[outLo]
    add l
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld [hl],6
    bit 0,d
    jr z,\1
    ld [hl],9
ENDM

SECTION "Wall trim",ROMX[$4405],BANK[1]
Trim:
    cp 4
    jr c,publish
    ld b,e
    ld a,d
    cp 32
    jr nc,publish
    ; Project floor + 8, then floor + 3. Moving back five rows in
    ; the interleaved height table toggles parity. The new low bit
    ; determines whether the high byte moves back two or three pages.
    add $dc
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld d,[hl]
    xor 1
    ld l,a
    rrca
    ld a,h
    sbc 2
    ld h,a
    ld e,[hl]
    ld a,d
    Stripe .next
.next
    ld a,e
    Stripe publish
    jr publish
TrimEnd:
    ASSERT @ <= $4468
SECTION "Terminal clip",ROMX[$4d9c],BANK[1]
Aperture:
    ; Carry from RRA selects the odd height in the projection table.
    ldh a,[depth]
    rla
    ld l,a
    ld e,[hl]
    ldh a,[topY]
    cp e
    jr nc,.floor
    push bc
    ld b,e
    ld c,0
    call $487b  ; upper clip after testing top, includes closed aperture
    pop bc
    ldh a,[eye]
    ld d,a
    ldh a,[topY]
.floor
    ; A already holds topY when there was no ceiling. Preserve it
    ; in E until the lower limit has been selected.
    ld e,a
    ld a,b
    sub d
    ld d,a
    jr c,.below
    cp 40
    jr nc,.above
.project
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld b,[hl]
    ld a,e
    cp b
    jr c,.clip
    ld b,a
.clip
    ldh a,[bottomY]
    sub b
    jr c,.short
    jr z,.short
    ; Keep both trim operands across the shared floor painter.
    push bc
    push de
    ld c,d
    inc c
    inc c
    call $480f  ; floor paint after clipping, C is the unclamped biased row
    pop de
    pop bc
    ld a,b
    sub e
    jp Finish
.short
    ; Bottom was no lower than the projected start. Recover it
    ; from the subtraction above without touching the aperture.
    add b
    sub e
    jp Finish
.below
    xor a
    jr .project
.above
    ld a,39
    jr .project
ApertureEnd:
    ASSERT @ <= $4e00
; Terminal-only striped fill in the gap between cache seeds and ramps.
; Even band pairs start on even addresses. INC L is safe on their
; first byte. The second byte advances HL across the page as needed.
SECTION "Striped walls",ROMX[$496a],BANK[1]
Tail:
    and $0f
    bit 0,e
    jr z,.even
    ld [hli],a
    dec b
    jp z,publish
.even
    swap c
    ld d,a
    ld a,c
    and 15
    ld c,a
    ld a,d
    srl b
    jr z,.last
    bit 0,b
    jr nz,.odd
.loop
    ld [hl],c
    inc l
    ld [hli],a
    dec b
.odd
    ld [hl],c
    inc l
    ld [hli],a
    dec b
    jr nz,.loop
    jp nc,publish
.last
    ; The original paired brush ends with its low nibble, even on
    ; an odd tail. A still holds that nibble here.
    ld [hl],a
    jp publish
TailEnd:
    ASSERT @ <= $49a0

DEF column EQU $ffa8
DEF axis EQU $ffa6
DEF direction EQU $ffc0
DEF near EQU $ffa4
DEF far EQU $ffaf
DEF edgeY EQU $ff9c
; Keep the axis flag in B while fetching material. Opaque walls fall
; through into depth output. The doubling strips bit 7 (orientation),
; leaving the same even index as the original seven-bit depth.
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
    ld b,a
    ldh a,[direction]
    jr z,.x
    inc d
    ld b,$80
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
    ldh a,[depth]
    or b
    ld [hl],a
.distance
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
    inc c
    ld a,c
    ldh [column],a
    cp 20
    jp c,$40ac
    jp $4503
.partial
    call $4508
    ld [hl],a
    set 5,l
    ld [hl],0
    ldh a,[depth]
    jr .distance
PublishEnd:
    ASSERT @ <= $44ee
