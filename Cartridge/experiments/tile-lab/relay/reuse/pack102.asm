; Shared Tiles, Hangar only. Input pointers select SRAM3 ($a...) or
; SRAM1 ($b...). All 20 are independent and the output addresses
; repeat at a fixed stride. Specialize each source and destination.
; Plain rows write directly to the 14 tile and 6 attribute addresses.
; Private posts start at $a700+28*x. Only two of their pair reads
; cross pages before the final row. The 64 wall slots start at
; $b404+32*k, where a 28-byte payload fits the same page.
MACRO PLAIN
    ld a,[$d4a8+x]
    ld l,a
    ld h,$4d
    ld b,[hl]
    ld hl,$d480+2*x
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,3
    bit 4,h
    jr z,.src{d:x}
    ld a,1
.src{d:x}
    ld [$4000],a
    ld a,[$d6d4+x]
    cp 28
    jr nc,.plain{d:x}
    ld de,$d000+x
    call Rows
    jp .finish{d:x}
.plain{d:x}
    FOR y,14
        IF y==10
            set 5,b
        ENDC
        ld a,[hli]
        swap a
        or [hl]
        IF (x==9 && y==1) || (x==18 && y==3)
            inc hl
        ELIF y<13
            inc l
        ENDC
        ld c,a
        ld a,[bc]
        ld [$d000+32*y+x],a
        IF y>=8
            ld [$d200+32*y+x],a
        ENDC
    ENDR
.finish{d:x}
ENDM

SECTION "Hangar post packer", ROMX[$4100], BANK[1]
Pack:
    FOR x,8
        PLAIN
    ENDR
    jp PackB

; D alternates between the tag and attribute pages from row 8 on.
; A join emits a fixed tag and an attribute; a plain pair writes
; identical bytes to both pages. Use INC HL for both possible wraps.
MACRO ADVANCE
    IF row == 7
        inc d
    ENDC
    IF row % 2 == 0
        set 5,e
    ELIF row < 13
        ld a,e
        add 32
        ld e,a
    ENDC
ENDM

MACRO PAIR
    IF row==10
        set 5,b
    ENDC
    ld a,[hli]
    IF \1
        ld c,a
        or [hl]
        cp 16
        jp nc,.join{d:row}
        ld a,c
    ENDC
    swap a
    or [hl]
    IF row==1 || row==3
        inc hl
    ELSE
        inc l
    ENDC
    ld c,a
    ld a,[bc]
    ld [de],a
    IF row>=8
        IF row%2==0
            set 1,d
        ELSE
            res 1,d
        ENDC
        ld [de],a
    ENDC
    IF \1
.out{d:row}
    ENDC
    ADVANCE
ENDM

; At entry C holds the top six bits and [HL] the bottom six.
; The two split pages give the low and high parts of $6000+64*C.
; Only risers require the extra indexed read and a separate tag.
MACRO SPECIAL
.join{d:row}
    ld a,[hli]
    push hl
    ld l,c
    ld h,$4e
    or [hl]
    inc h
    ld h,[hl]
    ld l,a
    IF row<8 || row%2==0
        ld a,142
        ld [de],a
        set 1,d
        ld a,[hl]
        pop hl
        ld [de],a
        IF row<8
            res 1,d
        ENDC
    ELSE
        ld a,[hl]
        pop hl
        ld [de],a
        res 1,d
        ld a,142
        ld [de],a
    ENDC
    jp .out{d:row}
ENDM

; The first marked band is a lower bound. Keep ordinary prefix
; rows branch-free and check every subsequent row for a join.
Rows:
    cp 16
    jr c,.low
    cp 20
    jp c,.eight
    cp 24
    jp c,.ten
    jp .twelve
.low
    cp 14
    jp nc,.seven
    cp 8
    jp nc,.four
    jp .marked0
    FOR i,5
        IF i==0
.four
            REDEF limit EQU 4
        ELIF i==1
.seven
            REDEF limit EQU 7
        ELIF i==2
.eight
            REDEF limit EQU 8
        ELIF i==3
.ten
            REDEF limit EQU 10
        ELSE
.twelve
            REDEF limit EQU 12
        ENDC
        FOR row,limit
            PAIR 0
        ENDR
        jp .marked{d:limit}
    ENDR
    FOR row,14
.marked{d:row}
        PAIR 1
    ENDR
    ret
    FOR row,14
        SPECIAL
    ENDR
PackEnd:
    ASSERT @ <= $4cd8

SECTION "Middle", ROMX[$5c00], BANK[1]
PackB:
    FOR x,8,12
        PLAIN
    ENDR
    jp PackC
PackBEnd:
    ASSERT @ <= $6000

SECTION "Middle right", ROMX[$7000], BANK[1]
PackC:
    FOR x,12,16
        PLAIN
    ENDR
    jp PackD
PackCEnd:
    ASSERT @ <= $7400

SECTION "Right", ROMX[$7c00], BANK[1]
PackD:
    FOR x,16,20
        PLAIN
    ENDR
    xor a
    ld [$4000],a
    ret
PackDEnd:
    ASSERT @ <= $8000
