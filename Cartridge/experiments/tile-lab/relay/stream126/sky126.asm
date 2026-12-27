; Bank 115. $407d already tested both materials. D is the projected
; far ceiling, strictly below the previous top. Still honor bottomY.
SECTION "Continuous sky", ROMX[$408b], BANK[1]
Continuous:
    ldh a,[$ffa0]
    ld e,a
    call BoundSky
    jp $4201
ContinuousEnd:
    ASSERT @ <= $4098

SECTION "Sky clip", ROMX[$4fdd], BANK[1]
BoundSky:
    ldh a,[$ffa1]
    cp d
    jr nc,.open
    cp e
    ret c
    ret z
    ld d,a
.open
    ld a,d
    ldh [$ffa0],a
    sub e
    ld b,a
    jp $4c90
BoundSkyEnd:
    ASSERT @ <= $4ff4

; Each direction points at a record with two code offsets and the
; fourteen variable rows. The remaining rows share one constant color.
; D:C = destination, E = first visible row, B = number of visible rows.
SECTION "Sky dispatch", ROMX[$4740], BANK[1]
Dispatch:
    ldh a,[$ffae]
    rra
    and $7e
    ld l,a
    ld h,$4f
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,e
    and a
    jp nz,Crop
    ld a,b
    sub 14
    jr c,.short
    ld b,a
    ld a,[hli]
    ld e,[hl]
    ld l,a
    ld h,$50
    ld a,8
    jp hl
.short
    inc l
    inc l
    ld e,c
    jp Copy
Tail:
    ld a,b
    and a
    ret z
    ld a,7
    jp $47b3
DispatchEnd:
    ASSERT @ <= $4775

; The start was clipped by a nearer ceiling. Draw at most the
; remaining variable rows, then resume the flat run at the new DE.
SECTION "Cropped sky", ROMX[$50b6], BANK[1]
Crop:
    ld a,14
    sub e
    jp c,Flat
    jp z,Flat
    cp b
    jr nc,.copy
    ; Preserve the extra flat rows while the variable part is copied.
    sub b
    cpl
    inc a
    push af
    ld a,14
    sub e
    ld b,a
    call .copy
    pop af
    ld b,a
    ld c,e
    jp Flat
.copy
    ld a,l
    add e
    add 2
    ld l,a
    ld e,c
    jp Copy
CropEnd:
    ASSERT @ <= $50dd

SECTION "Flat sky", ROMX[$4ff4], BANK[1]
Flat:
    ld h,d
    ld l,c
    jp Tail
FlatEnd:
    ASSERT @ <= $5000

SECTION "Sky row copy", ROMX[$50dd], BANK[1]
Copy:
    srl b
    jr nc,.even
    ld a,[hli]
    ld [de],a
    inc de
    ret z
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
CopyEnd:
    ASSERT @ <= $5100
