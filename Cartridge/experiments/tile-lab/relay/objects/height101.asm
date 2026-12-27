; Rapid actor projection in bank 241. The caller supplies the same
; 69-byte stack frame on fresh views and on still-list misses.
DEF kind EQU 28
DEF floorPtr EQU 43
DEF depth EQU 26
DEF precise EQU 50
DEF clamped EQU 51
DEF eye EQU 53
DEF screen EQU 59
DEF viewFloor EQU $c2d9
DEF picture EQU $5a31

SECTION "Height",ROMX[$576b],BANK[1]
Height:
    ; The nearest depth for each kind is even. Its low bit selects
    ; the precise patch projector. All kinds above 33 behave like 32.
    ld hl,sp+kind
    ld a,[hl]
    cp 34
    jr c,.lookup
    ld a,32
.lookup
    ld l,a
    ld h,HIGH(Limits)
    ld a,[hl]
    ld c,a
    and 1
    ld hl,sp+precise
    ld [hl],a
    res 0,c
    ld hl,sp+depth
    ld a,[hli]
    ld e,a
    ld a,[hl]
    ld d,a
    and a
    jr nz,.ready
    ld a,e
    cp c
    jr nc,.ready
    ld e,c
.ready
    ld hl,sp+clamped
    ld a,e
    ld [hli],a
    ld [hl],d
    ld hl,sp+11
    ld [hli],a
    ld [hl],d
    xor a
    ld hl,sp+16
    ld [hli],a
    ld [hl],a
    ld hl,sp+screen
    ld a,[hli]
    ld c,[hl]
    ld hl,sp+3
    ld [hli],a
    ld [hl],c

    ; Bias both signed floors by 128 before subtracting. Carry now
    ; supplies the high byte of the full signed difference.
    ld hl,sp+floorPtr
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hl]
    xor $80
    ld c,a
    ld a,[viewFloor]
    xor $80
    sub c
    ld l,a
    sbc a
    ld h,a
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,l
    add 41
    ld c,a
    ld a,h
    adc 0
    ld b,a
    ld hl,sp+kind
    ld a,[hl]
    sub 29
    cp 3
    jr nc,.ground
    ld a,c
    sub 8
    ld c,a
    ld a,b
    sbc 0
    ld b,a
.ground
    ld hl,sp+eye
    ld a,c
    ld [hli],a
    ld [hl],b

    ; ACTOR_BIN is z for 0..127, then 96 + (z >> 2). The last
    ; table bin is 255. Keep the original signed far division.
    ld a,e
    sub $80
    ld a,d
    sbc 2
    jp nc,.far
    ld a,d
    and a
    jr nz,.reduce
    bit 7,e
    jr z,.bin
.reduce
    srl d
    rr e
    srl d
    rr e
    ld a,e
    add 96
    ld e,a
.bin
    ld a,c
    sub 41
    or b
    jr nz,.scaled
    ld l,e
    ld h,$d8
    ld a,[hl]
    ld hl,sp+5
    ld [hli],a
    ld [hl],0
    jp picture

.scaled
    ; Signed BC times an unsigned nine-bit coefficient. The table
    ; maximum for a reachable bin is checked by the linker. Keep
    ; the low 24 product bits, including carry out of the low byte.
    ld d,0
    ld hl,$401d
    add hl,de
    add hl,de
    ld e,c
    ld d,b
    ld a,d
    rlca
    sbc a
    ld b,a
    ld a,[hli]
    ld c,a
    ld a,[hl]
    and a
    ld hl,0
    jr z,.low
    ld h,d
    ld l,e
    ld a,b
.low
    REPT 8
        add hl,hl
        rla
        sla c
        jr nc,:+
        add hl,de
        adc b
:
    ENDR
    ld d,a
    ld a,h
    add 56
    ld e,a
    ld a,d
    adc 0
    ld hl,sp+6
    ld [hld],a
    ld [hl],e
    jp picture
.far
    ld hl,sp+61
    ld a,c
    ld [hli],a
    ld a,b
    ld [hli],a
    rlca
    sbc a
    ld [hli],a
    ld [hl],a
    jp $59b5
HeightEnd:
    ASSERT @ <= $5900

SECTION "Nearest supported pose",ROMX[$5900],BANK[1]
Limits:
    db 132,132,132,132,160,132
    ds 14,112
    db 56+1
    ds 6,112
    db 160+1
    ds 4,112
    db 160,80+1
LimitsEnd:
    ASSERT @ == $5922
