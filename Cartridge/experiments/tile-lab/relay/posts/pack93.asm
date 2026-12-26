; Emit one pair of four-pixel bands. Argument 2 selects the full
; six-bit join path when the pair may contain a riser.
MACRO PACK_ROW
    REDEF row EQU \1
    IF row==10
        ; From row ten, deck tiles get their perspective from
        ; the writer. Normalize ordinary floor to a deck tag
        ; before the shoreline sweep. Preserve its palette bit.
        set 5,b
    ENDC
    ld a,[hli]
    IF \2
        ld c,a
        or [hl]
        and $f0
        jr nz,.join{d:row}
        ld a,c
    ENDC
    swap a
    or [hl]
    inc hl
    ld c,a
    ld a,[bc]
    ld [de],a
    IF row>=8
        set 1,d
        ld [de],a
        res 1,d
    ENDC
    IF \2
        jr .advance{d:row}
.join{d:row}
        ; Six bits per half. Store a pair index in the parallel
        ; attribute plane. Tag 142 survives the relief pass.
        ld a,[hli]
        push hl
        ld l,a
        ld a,c
        rrca
        rrca
        ld h,a
        and $c0
        or l
        ld l,a
        ld a,h
        and 15
        or $60
        ld h,a
        ld a,[hl]
        pop hl
        set 1,d
        ld [de],a
        res 1,d
        ld a,142
        ld [de],a
.advance{d:row}
    ENDC
    IF row % 2 == 0
        set 5,e
    ELIF row < 13
        ld a,e
        add 32
        ld e,a
    ENDC
    IF row==7
        inc d
    ENDC
ENDM

SECTION "Post packer",ROMX[$4100],BANK[3]
Pack:
    ld e,0
.next
    ld h,$d4
    ld a,e
    add $a8
    ld l,a
    ld a,[hl]
    add $d8
    ld l,a
    ld h,$4c
    ld b,[hl]
    ld a,e
    add LOW(flags)
    ld l,a
    ld h,HIGH(flags)
    ld c,[hl]
    ld h,$d4
    ld a,e
    add a
    add $80
    ld l,a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,3
    bit 4,h
    jr z,.src
    ld a,1
.src
    ld [$4000],a
    ld d,$d0
    ld a,c
    cp 28
    jp c,.select
    FOR y,14
        PACK_ROW y,0
    ENDR
.advanceColumn
    ld a,e
    sub $a0-1
    ld e,a
    cp 20
    jp nz,.next
    xor a
    ld [$4000],a
    ret

.select
    ; A holds the earliest possible riser in four-pixel bands.
    ; Round *down* to a safe prefix of whole eight-pixel rows.
    cp 14
    jr nc,.seven
    cp 8
    jp c,.marked0
    jr .four
.seven
    cp 20
    jp nc,.ten
    jr .sevenRows
    FOR cut,3
        IF cut==0
.four
            REDEF limit EQU 4
        ELIF cut==1
.sevenRows
            REDEF limit EQU 7
        ELSE
.ten
            REDEF limit EQU 10
        ENDC
        FOR y,limit
            PACK_ROW y,0
        ENDR
        jp .marked{d:limit}
    ENDR
    FOR y,14
.marked{d:y}
        PACK_ROW y,1
    ENDR
    jp .advanceColumn
PackEnd:
    ASSERT @ <= $4cd8
