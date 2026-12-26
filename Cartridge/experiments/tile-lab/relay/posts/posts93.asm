; Installed only in bank 115, the first-level secondary caster. Absolute
; continuations refer to the pinned v92 cartridge. The rest of the episode
; runs the original code in 232. Each section has an exclusive end label.
DEF lo EQU $ffa0
DEF hi EQU $ffa1
DEF originY EQU $ffa2
DEF depthBin EQU $ffa3
DEF nearSector EQU $ffa4
DEF post EQU $ffa8
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF farSector EQU $ffaf
DEF edgeY EQU $ff9c
DEF flags EQU $d6d4

SECTION "First marked row",ROMX[$5600],BANK[1]
FirstMark:
    ld a,28
    ld hl,flags
    REPT 20
        ld [hli],a
    ENDR
    xor a
    ldh [post],a
    ret
FirstMarkEnd:
    ASSERT @ <= $561d

; Bank 115 never runs the native DDA, leaving its first $98 bytes free.
SECTION "Sprite support",ROMX[$4000],BANK[1]
Support:
    ; B = upper plane height. The projected Y and its table address
    ; serve both depth clipping and sub-band edge placement.
    ldh a,[originY]
    ld c,a
    ld a,b
    sub c
    jr nc,.positive
    xor a
.positive
    call $46d5
    ldh [edgeY],a
    cp 28
    ret nc
    push hl
    add a
    add a
    ld c,a
    ldh a,[depthBin]
    or $80
    ld l,a
    ld h,$58
    ld e,[hl]
    ldh a,[$ff70]
    push af
    ld a,7
    ldh [$ff70],a
    ldh a,[post]
    ld d,a
    add $c0
    ld l,a
    ld h,$d3
    ld a,[hl]
    cp 8
    jr nc,.full
    inc [hl]
    ld l,a
    ld a,d
    add a
    add a
    add a
    add l
    ; q = 8*column+slot. Doubling $40+q produces the low byte
    ; and page carry of $d280+2*q without reloading q.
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
    ld [hl],c
    ld a,1
    ld [$ce04],a
.full
    pop af
    ldh [$ff70],a
    pop hl
    IF CULL
        ; EdgeY is the higher floor projected at this crossing. Its lower
        ; neighbor cannot paint any earlier. Return carry only when there
        ; is room, after recording all sprite support even on hidden steps.
        ldh a,[hi]
        ld c,a
        ldh a,[edgeY]
        cp c
    ELSE
        ldh a,[edgeY]
    ENDC
    ret
SupportEnd:
    ASSERT @ <= $4098

SECTION "Hit height change",ROMX[$4214],BANK[1]
Change:
    jp c,Down
    ld c,a
    push bc
    ld b,[hl]
    nop
    ; Preserve the rise probe at $421b for other experiments.
Up:
    call Support
    pop bc
    IF CULL
        jp nc,HiddenRise
    ENDC
    ; Keep the height/depth address for the fractional crest.
    ld d,h
    ld e,l
    ldh a,[nearSector]
    add $60
    ld l,a
    ld h,$57
    bit 0,[hl]
    jp nz,Wet
    ld a,c
    cp 3
    jr c,.bucket
    inc h
    cp 7
    jr c,.bucket
    inc h
.bucket
    ldh a,[farSector]
    ld l,a
    ld c,[hl]
    jp Face
ChangeEnd:
    ASSERT @ <= $424f

SECTION "Retire near plane",ROMX[$4665],BANK[1]
Down:
    push bc
    call Support
    pop bc
    IF CULL
        jr nc,Retired
    ENDC
    ld d,a
    ldh a,[originY]
    ld c,a
    ld a,b
    sub c
    add 2
    ld c,a
    ld a,d
    call Retire
Retired:
    ldh a,[farSector]
    ldh [nearSector],a
    jp $419f
Wet:
    ; Liquid-adjacent faces retain exactly the original shoreline tags.
    push bc
    call NearPlane
    pop bc
    ldh a,[farSector]
    ldh [nearSector],a
    ld a,c
    cp 5
    ld c,11
    jp c,$424f
    ld c,3
    jp $424f
Face:
    ; Adjacent heights share a page. The residuals for rows 12..21
    ; use exactly the same low byte as their integer projection.
    ld a,d
    sub $70
    cp 5
    jr nc,.level
    add $5a
    ld h,a
    ld l,e
    ld a,[hl]
    add c
    ld c,a
.level
    ; C already includes the fractional material profile.
    ldh a,[hi]
    ld d,a
    ld e,c
    push de
    call NearPlane
    pop de
    ldh a,[farSector]
    ldh [nearSector],a
    ld c,e
    ldh a,[edgeY]
    ld b,a
    ldh a,[lo]
    cp b
    jp c,Visible
    jp z,Visible
    ld b,a
    ld a,c
    and $38
    ld c,a
    jp Visible
HiddenRise:
    ; A ceiling at the same portal may have just closed the aperture.
    ; Retain the normal rise exit so depth stops at this crossing.
    ldh a,[farSector]
    ldh [nearSector],a
    jp $4263
DownEnd:
    ASSERT @ <= $46cd

SECTION "Fractional edges",ROMX[$5620],BANK[1]
Visible:
    ldh a,[hi]
    sub b
    jp c,$4263
    jr nz,.face
    ; A sub-band recovery is legal only if this very crossing
    ; actually painted the near floor at that height.
    ldh a,[lo]
    cp b
    jp nc,$4263
    ld a,d
    cp b
    jp z,$4263
    jp c,$4263
    ld a,c
    and $38
    or 6
    ld c,a
    ld a,1
    jr .draw
.face
    ld e,a
    ld a,b
    ldh [hi],a
    ld a,e
    dec a
    jr nz,.many
    ld a,c
    and 7
    jr z,.one
    ld a,c
    or 7
    ld c,a
.one
    ld a,1
    jr .draw
.many
    inc a
.draw
    ld e,b
    ld b,a
    ldh a,[post]
    add LOW(flags)
    ld l,a
    ld h,HIGH(flags)
    ; hi only decreases. Every successive visible face starts no
    ; lower than the previous one, even for a collapsed sliver.
    IF PREFIX
        ld [hl],e
    ELSE
        ld [hl],1
    ENDC
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    ld [hli],a
    dec b
    jp z,$4263
    and $38
    dec b
    jr z,.toe
    ; Emit up to three leading body bands, then groups of four.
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
    jp $4263
VisibleEnd:
    ASSERT @ <= $5700

SECTION "Paired height lookup",ROMX[$46db],BANK[1]
Height:
    ; A in [0,39] so ADD clears carry. The low row bit selects one
    ; of two heights at the same distance. No 16-bit index product.
    add $d4
    rra
    ld h,a
    ldh a,[depthBin]
    rla
    ld l,a
    ld a,[hl]
    ret
HeightEnd:
    ASSERT @ <= $46ea

SECTION "Level trim",ROMX[$441a],BANK[1]
Trim:
    ; Both trim planes previously used pointers into the old band table.
    ldh a,[depthBin]
    add a
    ld l,a
    ld h,$75
    ld a,[hl]
    push hl
    call $4448
    pop hl
    ld h,$72
    inc l
    ld a,[hl]
    call $4448
    jp $446e
TrimEnd:
    ASSERT @ <= $4434

SECTION "Floor materials",ROMX[$5525],BANK[1]
DeckBand:
    ; B = span, E = start, HL = SRAM. The first map's palette is
    ; immutable even while its heights, lighting and doors change.
    ld a,c
    cp 22
    jp nc,$4856
    ld d,a
    ld a,e
    sub 12
    jp c,$4856
    ld e,a
    push hl
    ldh a,[nearSector]
    or $80
    ld l,a
    ld h,$59
    ld a,[hl]
    bit 7,a
    jr z,.ramp
    and $0f
    pop hl
    jp $47b3
.ramp
    ; Ink rows follow the neutral rows at a stride of 22 * 16.
    add d
    ld hl,$49a9
    swap a
    ld d,a
    and $f0
    or e
    ld e,a
    ld a,d
    and $0f
    ld d,a
    add hl,de
    pop de
    jp $4844
DeckBandEnd:
    ASSERT @ <= $5600

SECTION "Project floor",ROMX[$47e6],BANK[1]
NearPlane:
    ; C keeps the biased floor row through lookup and clipping. The
    ; terminal wall and near side of an upward crossing use the same path.
    ldh a,[originY]
    ld c,a
    ld a,b
    sub c
    ld c,a
    inc c
    inc c
    jr nc,.positive
    xor a
.positive
    cp 40
    jr c,.height
    ld a,39
.height
    add $d4
    rra
    ld h,a
    ldh a,[depthBin]
    rla
    ld l,a
    ld a,[hl]
Retire:
    ld b,a
    ldh a,[lo]
    cp b
    jr c,.start
    ld b,a
.start
    ldh a,[hi]
    sub b
    ret c
    ret z
    ld e,b
    ld b,a
    ld a,e
    ldh [hi],a
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    jp DeckBand
NearPlaneEnd:
    ASSERT @ <= $4844
