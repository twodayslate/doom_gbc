; SM83 code for bank 115. The previous rasterizer uses the same column,
; sector, depth and projection tables. Keep its fixed stage entry points.
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF far EQU $ffaf
DEF column EQU $ffa8
DEF edgeY EQU $ff9c

; Preserve the sign of the subtraction until the clamp. Keep both
; exceptional levels out of the common path.
MACRO Row
    jr c,.low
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

; Form the height and depth slot addresses together. C holds the WRAM
; page, E is the support distance and D remains the projected band.
MACRO Support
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
    ; A is the previous clip count. Keep it while computing 8*x.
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

SECTION "Lower floors",ROMX[$4000],BANK[1]
Drop:
    ldh a,[eye]
    ld h,a
    ld a,b
    sub h
    Row a
    cp 28
    jr nc,.next
    ld d,a
    Support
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
.low
    xor a
    jr .valid
.high
    ld a,39
    jr .valid
DropEnd:
    ASSERT @ <= $407d

; The lower ceiling can still hide the rising floor. Both paths publish
; the clipping record. Use the restored projection address directly for the
; fractional crest while retaining the existing material selector.
SECTION "Rise", ROMX[$4c9c],BANK[1]
Rise:
    ld a,[hl]
    ld e,a
    sub d
    Row a
    cp 28
    jp nc,$46c5
    ld d,a
    ldh [edgeY],a
    push bc
    ld b,e
    push hl
    Support
    jp Bounds
.low
    xor a
    jr .valid
.high
    ld a,39
    jr .valid
RiseEnd:
    ASSERT @ <= $4d00

SECTION "Rise bounds",ROMX[$4687],BANK[1]
Bounds:
    ; Compare while D holds the band, then pop the address directly into DE.
    ldh a,[bottomY]
    cp d
    pop de
    pop bc
    jp c,$46c5
    jr z,$46c5
BoundsEnd:
    ASSERT @ <= $4691

; Merge the wet-edge color selection with span clipping. The old brush
; used 11 followed by 6 for small rises, 3 for tall ones, and 11 then 3
; for a tall rise that begins below the ceiling.
SECTION "Wet rise",ROMX[$46ae],BANK[1]
Wet:
    push bc
    call $47e6
    pop bc
    ldh a,[far]
    ldh [near],a
    ld a,c
    cp 5
    jp WetSpan
WetEnd:
    ASSERT @ <= $46c5

SECTION "Wet bounds",ROMX[$4250],BANK[1]
WetSpan:
    ; Preserve carry across both loads.
    ldh a,[edgeY]
    ld b,a
    ld c,11
    ldh a,[topY]
    jr c,.clipped
    ld c,3
    cp b
    jr nc,.clipped
    ld c,27
.clipped
    call WetFill
WetSpanEnd:
    ASSERT @ == $4263

; Space between the closed portal continuation and the cached ray save.
SECTION "Wet face brush",ROMX[$412d],BANK[1]
WetFill:
    cp b
    jr c,.over
    ld b,a
.over
    ldh a,[bottomY]
    sub b
    ret c
    ret z
    ld e,b
    ld b,a
    ld a,e
    ldh [bottomY],a
    ldh a,[$ffa9]
    add e
    ld l,a
    ldh a,[$ffaa]
    adc 0
    ld h,a
    ld a,c
    jp $4799
WetFillEnd:
    ASSERT @ <= $414e

; Keep the floor operands alive if no ceiling paint will be issued.
SECTION "Far ceiling test",ROMX[$4c60],BANK[1]
Lower:
    ld d,a
    ld a,[$c1b1]
    inc a
    jp nz,$41ef
    ldh a,[eye]
    ld h,a
    ld a,d
    sub h
    Row d
    ldh a,[topY]
    cp d
    jp c,$407d
    ld l,e
    ld h,$d8
    jp $41c7
.low
    xor a
    jr .valid
.high
    ld a,39
    jr .valid
LowerEnd:
    ASSERT @ <= $4c90

; Ramp colors fit within one ROM page per row. Each row has 16 samples.
; DE reads the source through E only. HL streams the destination through
; HLI, including the columns that cross a page. B holds the length.
SECTION "Ramp selector",ROMX[$4d45],BANK[1]
Ramp:
    add c
    add 10
    swap a
    ld c,a
    and $f0
    ld l,a
    ld a,c
    and 3
    add $49
    ld d,a
    ld a,e
    sub 12
    or l
    ld c,a
    ldh a,[$ffa9]
    add e
    ld l,a
    ldh a,[$ffaa]
    adc 0
    ld h,a
    ld e,c
    ; A three-byte copy per sample, entering at the final B copies.
    ld a,b
    add a
    add b
    cpl
    add LOW(Last+4)
    ld c,a
    ld b,HIGH(Last)
    push bc
    ret
RampEnd:
    ASSERT @ <= $4d6e

SECTION "Stream floor shades",ROMX[$5525],BANK[1]
Bands:
    REPT 15
        ld a,[de]
        ld [hli],a
        inc e
    ENDR
Last:
    ld a,[de]
    ld [hli],a
    ret
BandsEnd:
    ASSERT HIGH(Bands) == HIGH(Last)
    ASSERT @ <= $5564
