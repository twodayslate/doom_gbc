; Stage in bank 1, then link only the named ranges into bank 115.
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
DEF activeDoor EQU $c1b1

; B is a live world height. C carries the material bucket for a rise,
; or the original biased row for deck painting. HL is also the address
; used to sample a fractional crest. INC C preserves the borrow.
MACRO FLOOR_Y
    ldh a,[eye]
    IF \1
        ld c,a
        ld a,b
        sub c
        ld c,a
        inc c
        inc c
    ELSE
        ld d,a
        ld a,b
        sub d
    ENDC
    jr nc,.positive\@
    xor a
.positive\@
    cp 40
    jr c,.valid\@
    ld a,39
.valid\@
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld a,[hl]
ENDM

SECTION "Drop and support",ROMX[$4000],BANK[1]
Drop:
    FLOOR_Y 1
    cp 28
    jr nc,Retired
    call Record
    ld a,d
    call Retire
Retired:
    ldh a,[far]
    ldh [near],a
    jp $419f

; Preserve BC so a drop needs no pushes and no second height subtraction.
; D keeps the projected row until after clipping. Even a hidden edge
; above the screen bottom may participate in sprite occlusion.
Record:
    ld d,a
    ldh a,[depth]
    or $80
    ld l,a
    ld h,$58
    ld e,[hl]
    ldh a,[$ff70]
    push af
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
    pop af
    ldh [$ff70],a
    ret
DropEnd:
    ASSERT @ <= $4098

SECTION "Select rise",ROMX[$4214],BANK[1]
Change:
    jp c,Drop
    ; Save the near floor and delta. Support needs the far height,
    ; but NearPlane must still paint the near deck when we return.
    ld c,a
    push bc
    ld b,[hl]
    nop ; preserve the existing rise probe
Up:
    ASSERT @ == $421b
    jp Rise
ChangeEnd:
    ASSERT @ <= $424f

SECTION "Rise and support",ROMX[$4665],BANK[1]
Rise:
    FLOOR_Y 0
    cp 28
    jr nc,Offscreen
    ldh [edgeY],a
    push hl
    call Record
    pop hl
    pop bc
    ldh a,[bottomY]
    cp d
    jr c,Hidden
    jr z,Hidden
    ld d,h
    ld e,l
    ldh a,[near]
    add $60
    ld l,a
    ld h,$57
    bit 0,[hl]
    jr nz,Wet
    ld a,c
    cp 3
    jr c,.bucket
    inc h
    cp 7
    jr c,.bucket
    inc h
.bucket
    ldh a,[far]
    ld l,a
    ld c,[hl]
    jp Face
Wet:
    push bc
    call NearPlane
    pop bc
    ldh a,[far]
    ldh [near],a
    ld a,c
    cp 5
    ld c,11
    jp c,$424f
    ld c,3
    jp $424f
Offscreen:
    pop bc
Hidden:
    ldh a,[far]
    ldh [near],a
    jp $4263
RiseEnd:
    ASSERT @ <= $46cd

SECTION "Fractional crest",ROMX[$421e],BANK[1]
Face:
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
    ldh a,[bottomY]
    ld d,a
    ld e,c
    push de
    call NearPlane
    pop de
    ldh a,[far]
    ldh [near],a
    ld c,e
    ldh a,[edgeY]
    ld b,a
    ldh a,[topY]
    cp b
    jr c,.show
    jr z,.show
    ld b,a
    ld a,c
    and $38
    ld c,a
.show
    jp $5620
FaceEnd:
    ASSERT @ <= $424f

SECTION "Projected floor",ROMX[$47e6],BANK[1]
NearPlane:
    FLOOR_Y 1
    cp 28
    ret nc
Retire:
    ld b,a
    ldh a,[topY]
    cp b
    jr c,.start
    ld b,a
.start
    ldh a,[bottomY]
    sub b
    ret c
    ret z
    ld e,b
    ld b,a
    ld a,e
    ldh [bottomY],a
    ld a,c
    cp 22
    jr nc,.fallback
    ld a,e
    cp 12
    jr c,.fallback
    ldh a,[near]
    or $80
    ld l,a
    ld h,$59
    ld a,[hl]
    bit 7,a
    jp z,Deck
    and $0f
    jr .solid
.fallback
    ld a,7
.solid
    ld c,a
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    jp $47b3
NearPlaneEnd:
    ASSERT @ <= $4844

SECTION "Floor ramp",ROMX[$5525],BANK[1]
Deck:
    ; A = ramp base, C = biased row, E = first visible band.
    ; $49a0 is row zero, $4b00 is row 22. Align the source so
    ; the low nibble of L can hold the in-row offset directly.
    add c
    add 10
    swap a
    ld h,a
    and $f0
    ld l,a
    ld a,h
    and 3
    add $49
    ld h,a
    ld a,e
    sub 12
    or l
    ld l,a
    ldh a,[outLo]
    add e
    ld e,a
    ldh a,[outHi]
    adc 0
    ld d,a
    jp $4844
DeckEnd:
    ASSERT @ <= $555a

; A lower far ceiling can extend the same strip of sky. With no active
; shutter and sky on both sides, its clamped Y covers the whole union.
; All other crossings take the ordinary two-plane path.
SECTION "Upper change",ROMX[$41ec],BANK[1]
Upper:
    jp c,BothTops
    call $485b
    ld a,[activeDoor]
    inc a
    jr z,$4201
    call $48bf
    jr $4201
UpperEnd:
    ASSERT @ <= $4201

SECTION "Continuous sky",ROMX[$4c69],BANK[1]
BothTops:
    ; E = near sector, C = far sector. HL originally names the near
    ; ceiling. The sky bits are per-sector constants.
    ld h,$49
    ld a,[hl]
    inc a
    jr nz,.split
    ld l,c
    ld a,[hl]
    inc a
    jr nz,.split
    ld a,[activeDoor]
    inc a
    jr nz,.split
    ld h,$d9
    call $485b
    jp $4201
.split
    ld h,$d9
    ld l,e
    call $485b
    call $48bf
    jp $4201
BothTopsEnd:
    ASSERT @ <= $4d00

SECTION "Sky destination",ROMX[$4c90],BANK[1]
DrawSky:
    ldh a,[outLo]
    add e
    ld c,a
    ldh a,[outHi]
    adc 0
    ld d,a
    jp Sky
DrawSkyEnd:
    ASSERT @ <= $4d00

SECTION "Sky columns",ROMX[$4740],BANK[1]
Sky:
    ; HL = aligned source plus start row. DE = destination. The same
    ; 25 distinct columns serve all 256 angles, including sky at doors.
    ldh a,[$ffae]
    ld l,a
    ld h,$4e
    ld a,[hl]
    inc h
    ld h,[hl]
    add e
    ld l,a
    ld e,c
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
SkyEnd:
    ASSERT @ <= $4799

SECTION "Wall phase",ROMX[$42fc],BANK[1]
Phase:
    ld c,$34
    cp $fe
    jr z,$4366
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
    add b
    ldh [edgeY],a
    ld b,a
    ldh a,[depth]
    cp 68
    jr nc,$4366
    ld c,4
    cp 55
    jr nc,$4366
    ld a,b
    and 63
    jr .lookup
.vertical
    bit 0,a
    ldh a,[offset]
    jr z,.plainY
    cpl
.plainY
    ld b,a
    ldh a,[$ffac]
    add b
    ldh [edgeY],a
    ld b,a
    ldh a,[depth]
    inc c
    cp 68
    jr nc,$4366
    ld c,5
    cp 55
    jr nc,$4366
    ld a,b
    and 63
    or 64
.lookup
    ld l,a
    ld h,$54
    ld c,[hl]
    jr $4366
PhaseEnd:
    ASSERT @ <= $4366

; For ordinary terminal walls call each plane directly. A door at
; $426f keeps its complete live path, including the two-plane helper.
SECTION "Terminal surfaces",ROMX[$43e7],BANK[1]
Terminal:
    push bc
    ldh a,[near]
    ld l,a
    ld h,$d9
    call $485b
    ldh a,[near]
    ld l,a
    ld h,$d8
    ld b,[hl]
    call $47e6
    pop bc
    ldh a,[topY]
    ld b,a
    ldh a,[bottomY]
    sub b
    jp FinishWall
TerminalEnd:
    ASSERT @ <= $4405

SECTION "Final paint",ROMX[$4d00],BANK[1]
FinishWall:
    jp z,$446e
    jp c,$446e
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
    jr c,.plain
    call Pair
    jp $446e
.plain
    ldh a,[bottomY]
    ldh [topY],a
    ld a,c
    push de
    call $47b3
    pop de
    ld b,e
    jp $4405
FinishWallEnd:
    ASSERT @ <= $4e00

; Test the current top first. Only visible spans need the second limit.
; When the aperture is closed (top >= bottom), leave both limits intact.
SECTION "Upper span",ROMX[$4876],BANK[1]
TopClip:
    ld b,a
    ldh a,[topY]
    cp b
    ret nc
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
Choose:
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
    jp Pair
.sky
    ld a,c
    and a
    jp z,DrawSky
    ldh a,[far]
    ld l,a
    ld a,[hl]
    inc a
    jr nz,.solid
    jp DrawSky
TopClipEnd:
    ASSERT @ <= $48bf

; Both the ordinary canvas and the reusable post start at even addresses.
; After a possible leading half the next address is even, so INC L cannot
; carry. An unpaired final band is selected by the carry from SRL.
SECTION "Striped walls",ROMX[$5690],BANK[1]
Pair:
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
    ret nc
.last
    ; The original paired brush ends with its low nibble, even on
    ; an odd tail. A still holds that nibble here.
    ld [hl],a
    ret
PairEnd:
    ASSERT @ <= $56bd
