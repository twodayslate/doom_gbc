; Read the uncorrected depth through DE, then keep HL at the terminal
; data. Sector IDs are below 126. Only a terminal has bit seven set.
SECTION "Depth and sector",ROMX[$419f],BANK[1]
Record:
    ldh a,[$ffa5]
    ld l,a
    ld h,$d7
    ld e,[hl]
    inc l
    inc l
    inc l
    ld a,[hl]
    ldh [$ffaf],a
    ld c,a
    add a
    ldh a,[$ffab]
    ld d,a
    ld a,[de]
    ldh [$ffa3],a
    jr c,Terminal
    ld a,l
    inc a
    ldh [$ffa5],a
    ldh a,[$ffa4]
    ld e,a
    ld l,a
    ld h,$d9
    ld b,[hl]
    ld l,c
    ld a,[hl]
    ld l,e
    cp b
    jr nz,$41ec
    dec h
FloorPair:
    ld b,[hl]
    ld l,c
    ld a,[hl]
    sub b
    jr nz,$4214
    ld a,l
    ldh [$ffa4],a
    jr Record
Terminal:
    dec l
    ld a,[hld]
    ldh [$ffa7],a
    ld a,[hl]
    ldh [$ffa6],a
    ld a,c
    jp $426f
RecordEnd:
    ASSERT @ <= $41ec
