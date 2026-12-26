; The projected heights are monotone at fixed depth. When the far ceiling
; is higher, drawing the near surface fully consumes the far one's span.
; A moving shutter can have a fractional height, so keep its live path.
SECTION "Ceiling crossing",ROMX[$41ec],BANK[1]
Ceiling:
    jr c,.both
    call NearCeiling
    ld a,[activeDoor]
    inc a
    jr z,$4201
    jr .far
.both
    call NearCeiling
.far
    call FarCeiling
    jr $4201
CeilingEnd:
    ASSERT @ <= $4201

SECTION "Upper clipping",ROMX[$485b],BANK[1]
MACRO PROJECT_TOP
    ; The two heights on each page share the same seven depth bits.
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
ENDM
NearCeiling:
    PROJECT_TOP
    and a
    ret z
    ld c,0
Clip:
    ld b,a
    ldh a,[bottomY]
    cp b
    jr nc,.end
    ld b,a
.end
    ldh a,[topY]
    cp b
    ret nc
    ld e,a
    ld a,b
    ldh [topY],a
    sub e
    ld b,a
Choose:
    ; Select the material after clipping. FF denotes sky, C0 a
    ; striped ceiling and 00 a solid one. An upper wall keeps ink
    ; 7 unless the sky continues through both sectors.
    ldh a,[near]
    ld l,a
    ld h,$49
    ld a,[hl]
    inc a
    jr z,.sky
    ld a,c
    and a
    jr nz,.solid
    ld c,[hl]
.solid
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    bit 7,c
    jp z,$47b3
    jp PairFill
.sky
    ld a,c
    and a
    jr z,.both
    ldh a,[far]
    ld l,a
    ld a,[hl]
    inc a
    jr nz,.solid
.both
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    push hl
    jp Sky
FarCeiling:
    ldh a,[far]
    ld l,a
    ld h,$d9
    PROJECT_TOP
    ld c,7
    ld e,a
    ld a,[activeDoor]
    inc a
    ld a,e
    jp nz,$4527
    and a
    ret z
    jr Clip
NearCeilingEnd:
    ASSERT @ <= $4900

SECTION "Terminal surfaces",ROMX[$4279],BANK[1]
Planes:
    ldh a,[near]
    ld l,a
    ld h,$d9
    call NearCeiling
    ldh a,[near]
    ld l,a
    ld h,$d8
    ld b,[hl]
    jp $47e6
PlanesEnd:
    ASSERT @ <= $428f

SECTION "Ceiling paint",ROMX[$473d],BANK[1]
Paint:
    ; An active door can fall back to the ordinary upper fill.
    ; Reuse the clipped span from $4702 without retiring it twice.
    jp Choose
Sky:
    IF STREAM
        ldh a,[angle]
    ELSE
        ldh a,[column]
        add $4d
        ld l,a
        ld h,$5f
        ld a,[$c197]
        add [hl]
    ENDC
    and $fc
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld d,0
    add hl,de
    ld de,$4c69
    add hl,de
    pop de
    ; The sky can span 28 bands. Keep the original short loop for
    ; floor ramps, which are usually only one or two bands long.
    srl b
    jr nc,.even
    ld a,[hli]
    ld [de],a
    ret z
    inc de
.even
    srl b
    jr nc,.groups
    REPT 2
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    ret z
.groups
    REPT 4
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    dec b
    jr nz,.groups
    ret
PaintEnd:
    ASSERT @ <= $4799

SECTION "Wall colors",ROMX[$42fc],BANK[1]
Colors:
    ld c,$34
    cp $fe
    jr z,$4366
    ; Compute the joint and wall orientation together. Each axis
    ; uses the opposite camera coordinate as its texture origin.
    ldh a,[axis]
    and a
    ldh a,[direction]
    jr nz,.vertical
    bit 1,a
    ldh a,[offset]
    jr z,.plainX
    cpl
.plainX
    ld b,a
    ldh a,[$ffad]
    ld c,4
    jr .phase
.vertical
    bit 0,a
    ldh a,[offset]
    jr z,.plainY
    cpl
.plainY
    ld b,a
    ldh a,[$ffac]
    ld c,5
.phase
    add b
    ldh [hit],a
    ld b,a
    ldh a,[depth]
    cp 55
    jr nc,.distant
    ld a,b
    and 63
    cp 28
    jr nc,$4366
    cp 12
    jr c,.joint
    set 4,c
    jr $4366
.joint
    ld a,c
    cp 5
    ld c,$54
    jr nz,$4366
    ld c,$45
    jr $4366
.distant
    cp 68
    jr c,$4366
    ld a,c
    or $30
    ld c,a
    jr $4366
ColorsEnd:
    ASSERT @ <= $4366

SECTION "Limit wall fill",ROMX[$43e7],BANK[1]
Wall:
    push bc
    call Planes
    pop bc
    ; The remaining opening ends exactly at bottomY. Bypass the
    ; generic clamp and paint dispatcher for this final span.
    ldh a,[topY]
    ld b,a
    ldh a,[bottomY]
    sub b
    jp z,$446e
    jp c,$446e
    jp FillWall
WallEnd:
    ASSERT @ <= $43fd

SECTION "Final span",ROMX[$555a],BANK[1]
FillWall:
    ; At a terminal wall only tags 4 and 5 need both endpoints
    ; for trim. All other colors can finish directly after painting.
    ld e,b
    ld b,a
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    cp $10
    jr nc,.paired
    ldh a,[bottomY]
    ldh [topY],a
    ld a,c
    push de
    call $47b3
    pop de
    ld b,e
    jp $4405
.paired
    call PairFill
    jp $446e
FillWallEnd:
    ASSERT @ <= $55c0

; Two alternating nibbles, clipped to the parity of the starting
; band. Emit the odd leading/trailing halves exactly like $47c8.
SECTION "Paired stripe",ROMX[$5690],BANK[1]
PairFill:
    and $0f
    bit 0,e
    jr z,.even
    ld [hli],a
    dec b
    ret z
.even
    swap c
    ld d,a
    ld a,c
    and 15
    ld c,a
    ld a,d
    ld e,b
    srl b
    jr z,.tail
    srl b
    jr nc,.pairs
    ld [hl],c
    inc hl
    ld [hli],a
    jr z,.tail
.pairs
    REPT 2
        ld [hl],c
        inc hl
        ld [hli],a
    ENDR
    dec b
    jr nz,.pairs
.tail
    bit 0,e
    ret z
    ld [hl],a
    ret
PairFillEnd:
    ASSERT @ <= $5700

SECTION "Whole post eligibility",ROMX[$4366],BANK[1]
Reusable:
    ldh a,[topY]
    and a
    jp nz,Wall
    ldh a,[bottomY]
    cp 28
    jr nz,Wall
    ldh a,[near]
    ld l,a
    ld h,$49
    ld a,[hl]
    inc a
    jr z,Wall
    ld a,1
    ld [$4000],a
    jr $4385
ReusableEnd:
    ASSERT @ <= $4385
