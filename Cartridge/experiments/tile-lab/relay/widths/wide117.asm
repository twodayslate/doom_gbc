; Shared Tiles, Hangar grid hits only. A group has 2, 4 or 8 real rays
; at the same tile index. Only the final pass visits the sprite pipeline.
DEF PassIndex EQU $d6fd
DEF Angles EQU $d42b
DEF Fraction EQU $d6e9
DEF FarCall EQU $3ea7
DEF Count EQU 1 << Levels

MACRO BankCall
    ld e,\1
    ld hl,\2
    call FarCall
ENDM

SECTION "Group", ROMX[$4400], BANK[1]
Batch:
    xor a
    ld [PassIndex],a
    ld hl,$4600
.next
    ld de,Angles
    call .copy
    ld de,Fraction
    call .copy
    push hl
    BankCall 115,$4098
    ; This call must precede writes to the display buffer, including
    ; the first temporary plane. It also sets A=1 for the caller.
    call $41a3
    pop hl
    ld a,[PassIndex]
    cp Count-1
    ld a,1
    ret z
    push hl
    BankCall 234,$718b
    IF !SPLIT
    BankCall 236,$627d
    ld a,[PassIndex]
    and a
    jr nz,.deckReady
    BankCall 236,$5f24
.deckReady
    BankCall 118,$4000
    BankCall 110,Fold
    ENDC
    ; Both rising and falling surfaces add clip entries in WRAM 7.
    ; Discard intermediate lists. The last pass owns the per-tile list.
    ldh a,[$ff70]
    ld b,a
    ld a,7
    ldh [$ff70],a
    xor a
    ld [$ce04],a
    ld hl,$d3c0
    REPT 20
        ld [hli],a
    ENDR
    ld a,b
    ldh [$ff70],a
    ld hl,PassIndex
    inc [hl]
    pop hl
    jp .next
.copy
    REPT 20
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ret
BatchEnd:
    ASSERT @ <= $4600

; Select the complementary page pair for the precise subray. L must
; retain the rounded angle for the shifted panorama lookup.
SECTION "Fraction", ROMX[$4200], BANK[1]
Fine:
    ld c,l
    ldh a,[$ffa8]
    add LOW(Fraction)
    ld l,a
    ld h,HIGH(Fraction)
    ld h,[hl]
    ld l,c
    ld b,[hl]
    inc h
    ld c,[hl]
    push bc
    IF FINE_PATH
        ; Each quarter-angle in the same yaw bin picks one of at most
        ; two bearings. Decode from the shifted fan and the fraction.
        ld a,h
        rrca
        and 3
        xor 2
        add $6e
        ld b,a
        ld a,[$d61c]
        ld h,a
        ld l,[hl]
        ld h,b
        ld l,[hl]
        ld a,[$d61e]
        or l
        ld l,a
        jp $d621
    ELSE
        jp $d61b
    ENDC
FineEnd:

SECTION "Direction", ROMX[$40be], BANK[2]
Direction:
    ldh a,[$ffa8]
    add LOW(Angles)
    ld l,a
    ld h,HIGH(Angles)
    ld a,[$c197]
    add [hl]
    ldh [$ffae],a
    ld l,a
    ld h,$53
    ld a,[hl]
    ldh [$ffc0],a
    ; Rounded bearings alias between phases. Ignore the stationary
    ; whole-angle stream pool and lend its storage to the join stack.
    jp $d600
DirectionEnd:
    ASSERT @ < $418d

IF !SPLIT
SECTION "Final", ROMX[$47c0], BANK[3]
Last:
    call $4000
    ld a,[$d602]
    cp 20
    ret nz
    ld hl,Fold
    ld e,110
    jp FarCall
LastEnd:
    ASSERT @ <= $4800

; SRAM 1, A400/A800/AC00. Each saved level holds 14x20 visible
; tile and attribute cells. Save the left depth field in the unused tail.
SECTION "Reduce", ROMX[$6c00], BANK[4]
Fold:
    ld a,1
    ld [$4000],a
    ld a,[PassIndex]
    ; Saving the left depth in each group restores two 4px occlusion
    ; lanes when the rightmost pass returns to the sprite compositor.
    cp (1<<(Levels-1))-1
    call z,.saveDepth
    ld a,[PassIndex]
    ; PassIndex is zero-based. Save on a 0 bit and join on every trailing 1.
    ld b,$a4
    REPT Levels
        rrca
        jp nc,.save
        push af
        push bc
        call .join
        pop bc
        pop af
        inc b
        inc b
        inc b
        inc b
    ENDR
    ; Full 16-bit increments must cross $c1ff into the last two lanes.
    ld hl,$b000
    ld de,$c1b8
    REPT 20
        ld a,[hli]
        ld [de],a
        inc e
        ld a,[hli]
        ld [de],a
        inc de
        inc de
        inc de
    ENDR
    ; This frame borrowed the stationary raw-ray pages. Invalidate the
    ; corresponding epoch tags before another mode can ever use them.
    ld hl,$a100
    xor a
.clean
    REPT 16
        ld [hli],a
    ENDR
    cp l
    jr nz,.clean
.exit
    xor a
    ld [$4000],a
    ret
.saveDepth
    ld hl,$c1b8
    ld de,$b000
    REPT 20
        ld a,[hli]
        ld [de],a
        inc e
        ld a,[hli]
        ld [de],a
        inc e
        inc hl
        inc hl
    ENDR
    ret
.save
    ld d,b
    ld e,0
    ld hl,$d000
    call .plane
    ld hl,$d200
    inc d
    ld e,0
    call .plane
    jp .exit
.plane
    ld b,14
.row
    REPT 20
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ld a,l
    add 12
    ld l,a
    ld e,a
    jr nc,.same
    inc h
    inc d
.same
    dec b
    jr nz,.row
    ret
.join
    ld c,0
    ld de,$d000
.loop
    ld a,[bc]
    ld l,a
    ld a,[de]
    cp l
    jr nz,.mix
    set 1,b
    set 1,d
    ld a,[bc]
    ld l,a
    ld a,[de]
    res 1,b
    res 1,d
    cp l
    jr z,.next
.mix
    ; A class is one of eight coverage shapes on one of six ramps.
    ; Flips and VRAM bank are baked into the eight ink pages.
    push bc
    set 1,b
    ld a,[bc]
    ld l,a
    ld h,$5d
    ld a,[hl]
    inc h
    ld h,[hl]
    res 1,b
    ld l,a
    ld a,[bc]
    ld b,l
    ld l,a
    ld a,[hl]
    or b
    ld b,a
    set 1,d
    ld a,[de]
    ld l,a
    ld h,$5d
    ld c,[hl]
    inc h
    ld h,[hl]
    res 1,d
    ld a,[de]
    ld l,a
    ld a,[hl]
    or c
    ld c,a
    ld a,b
    rrca
    rrca
    ld h,a
    and $c0
    or c
    ld l,a
    ld a,h
    and 15
    or $60
    ld h,a
    ld a,[hl]
    ld [de],a
    set 4,h
    set 1,d
    ld a,[hl]
    ld [de],a
    res 1,d
    pop bc
.next
    inc c
    inc e
    ld a,e
    and 31
    cp 20
    jp nz,.loop
    ld a,e
    add 12
    ld c,a
    ld e,a
    jr nc,.check
    inc b
    inc d
.check
    bit 0,d
    jp z,.loop
    cp $c0
    jp c,.loop
    ret
FoldEnd:
    ASSERT @ <= $7000
ENDC
