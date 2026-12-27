SECTION "Shutter selection",ROMX[$4470], BANK[1]
Select:
    ld a,b
    ld [$d628],a
    swap a
    rrca
    ld l,a
    and 3
    or $44
    ld h,a
    ld a,l
    and $f8
    ld l,a
    ld a,c
    swap a
    and 7
    or l
    ld l,a
    ld a,[hl]
    ld hl,$d632
    cp [hl]
    ret z
    push de
    push bc
    ld de,$d632
    ld hl,$4332
    cp 6
    jr z,.copy
    inc h
.copy
    ld b,ShortEnd-Short
.loop
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.loop
    pop bc
    pop de
    ret
SelectEnd:
    ASSERT @ <= $44f8

SECTION "No shutters",ROMX[$4432], BANK[1]
Short:
    ld de,$d700
    ld a,[hli]
    ld [de],a
    ld e,3
    ld a,[hli]
    cp 126
    jr nc,$445e
.next
    ld [de],a
    inc e
    ld a,[hli]
    ld [de],a
    inc e
    inc e
    inc e
    ld a,[hli]
    cp 126
    jr c,.next
    jr $445e
ShortEnd:
    ASSERT @ <= $445e
