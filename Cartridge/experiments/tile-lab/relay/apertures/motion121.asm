; Native codes are assembled as one bank, then linked at the labelled
; addresses in 234 (entry), 20 (rays), and 116 (merge).
DEF Pass EQU $d6fd
DEF HasClip EQU $b328
DEF Clip EQU $b300
DEF LaneDepth EQU $b330
DEF ActiveDoor EQU $c1b1

; Original retry_window SRAM reset plus a per-world-draw validity flag.
; Both paired hits and live fallbacks bypass the grid and see no old clip.
SECTION "Clear", ROMX[$7087], BANK[1]
Reset:
    ld hl,$4000
    ld [hl],3
    xor a
    ld [$b830],a
    ld [hl],1
    ld [HasClip],a
    ld [HasClip+1],a
    ld [hl],a
    ret
ResetEnd:
    ASSERT @ <= $70a2

SECTION "Portal dispatch", ROMX[$449b], BANK[1]
Dispatch:
    ld a,[ActiveDoor]
    cp 255
    jr nz,.active
    ; The grid uses at most 32 records of four bytes each from D700.
    ; D780..D7ff is the unused tail of the current ray workspace.
    ld hl,Plain
    ld b,PlainEnd-Plain
    call Install
    jp $4400
.active
    ld c,a
    ld a,1
    ld [$4000],a
    xor a
    ld hl,Clip
    REPT 40
        ld [hli],a
    ENDR
    ld [$4000],a
    ld hl,Sink
    ld b,SinkEnd-Sink
    push bc
    call Install
    pop bc
    ; Fast path only on animated frames. At rest or while held open
    ; the normal pair of samples supplies both depth lanes.
Gate:
    ldh a,[$ff70]
    ld b,a
    ld a,7
    ldh [$ff70],a
    ld h,$dd
    ld l,c
    ld d,[hl]
    ld a,b
    ldh [$ff70],a
    ; Keep the light pass while travelling through the rail corridor
    ; with an active door. Release or turn restores the normal pair.
    ld a,[$c1a5]
    and 12
    jr z,.lift
    ld a,[$c197]
    and 127
    cp 64
    jr nz,.lift
    ld a,c
    cp 76
    jr z,.aisle
    cp 81
    jr nz,.lift
.aisle
    ld hl,$c182
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld bc,-3689
    add hl,bc
    ld a,h
    and a
    jr nz,.reload
    ld a,l
    cp 239
    jr nc,.reload
    ld hl,$c184
    ld a,[hli]
    ld b,[hl]
    ld c,a
    ld hl,-1842
    add hl,bc
    jr nc,.reload
    ld hl,-2753
    add hl,bc
    jr nc,Fast
.reload
    ld a,[ActiveDoor]
    ld c,a
.lift
    ld a,d
    cp 4
    jp nc,$4400
    call Nearby
    jp nc,$4400
Fast:
    ld a,2
    ld [Pass],a
    ld hl,$46c0
    jp $4407
Install:
    ld de,$d780
.copy
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.copy
    ret
Plain:
    ld h,$d9
    ld a,[hl]
    jp $4573
PlainEnd:
Sink:
    ld h,$d9
    ld a,[hl]
    call $4573
    ldh a,[$ffa0]
    and a
    ret z
    ld c,a
    ldh a,[$ffa8]
    add a
    ld l,a
    ld h,$b3
    ld a,1
    ld [$4000],a
    ld [HasClip],a
    ld a,[Pass]
    cp 1
    jr nz,.lane
    inc l
.lane
    ; For a nested aperture, clip at the nearest leaf.
    ld b,a
    ld a,[hl]
    and a
    jr nz,.done
    ld [hl],c
    ld a,b
    cp 2
    jr nz,.one
    inc l
    ld [hl],c
    dec l
.one
    ld a,l
    add LaneDepth-Clip
    ld l,a
    ldh a,[$ffa3]
    ld [hl],a
    ld a,b
    cp 2
    jr nz,.done
    inc l
    ldh a,[$ffa3]
    ld [hl],a
.done
    ld a,3
    ld [$4000],a
    ret
SinkEnd:
    ASSERT SinkEnd-Sink <= 128
DispatchEnd:
    ASSERT @ <= $4600

; Test the camera against the footprint of this leaf. C is the actual
; mover sector. Each entry gives the address of the axis coordinate,
; both face planes, lateral origin, width, and inward facing direction.
; Outside the forward cone or during traversal, use both samples.
SECTION "Close approach", ROMX[$4650], BANK[1]
Nearby:
    ld a,c
    cp 128
    jr nc,.far
    ld l,a
    ld h,$47
    ld a,[hl]
    and a
    ret z
    ld l,a
    ld a,[hli]
    ld c,a
    ld b,$c1
    ; distance to low face in [-80, -1], or high face in [1, 80]
    call Difference
    jr nc,.high
    cp 176
    jr c,.far
    ld a,d
    cp $ff
    jr nz,.far
    inc l
    inc l
    ld e,0
    jr .across
.high
    call Difference
    or a
    jr z,.far
    cp 81
    jr nc,.far
    ld a,d
    and a
    jr nz,.far
    ld e,128
.across
    ld a,c
    xor 6 ; $82 <-> $84
    ld c,a
    call Difference
    cp [hl]
    jr nc,.far
    ld a,d
    and a
    jr nz,.far
    inc l
    ld a,[$c197]
    sub [hl]
    sub e
    add 32
    cp 65
    ret
.far
    and a
    ret
Difference:
    ld a,[bc]
    sub [hl]
    inc l
    push af
    inc c
    ld a,[bc]
    sbc [hl]
    ld d,a
    dec c
    inc l
    pop af
    rlc d
    rrc d ; carry = sign of high byte
    ret
NearbyEnd:
    ASSERT @ <= $4700

SECTION "Single pass exit", ROMX[$7f24], BANK[1]
Merge:
    ld a,[Pass]
    cp 2
    jr z,.direct
    ld a,1
    ld [de],a
    ld hl,$5500
    ld e,110
    jp $3ea7
.direct
    xor a
    ld [de],a
    ret
MergeEnd:
    ASSERT @ <= $8000
