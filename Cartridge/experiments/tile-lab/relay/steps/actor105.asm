; Bank 250. Keep the proof map, radius test, fall restrictions and
; exact sloping line path. The original 31-byte frame and epilogue
; service all three exits. The actor frame holds signed heights.
SECTION "Actor block", ROMX[$42c2], BANK[1]
Actor:
    add sp,-31
    ld hl,sp+27
    ld a,c
    ld [hli],a
    ld a,b
    ld [hli],a
    ld a,e
    ld [hli],a
    ld [hl],d
    ; Keep all nine high bits, including for out-of-range probes.
    ld a,c
    add a
    ld a,b
    rla
    ld e,a
    ld a,0
    rla
    ld d,a
    ld a,[$c100]
    ld c,a
    ld b,0
    call $0f35
    ld hl,sp+29
    ld a,[hli]
    add a
    ld a,[hl]
    rla
    ld e,a
    ld a,0
    rla
    ld d,a
    ld h,b
    ld l,c
    add hl,de
    ld b,h
    ld c,l
    ld hl,sp+21
    ld a,c
    ld [hli],a
    ld [hl],b
    ; Height, sector, from.
    ld hl,sp+34
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,sp+4
    ld a,c
    ld [hli],a
    xor a
    ld [hl],a
    ld l,d
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld b,h
    ld c,l
    ld hl,sp+6
    ld a,c
    ld [hli],a
    ld [hl],b
    ld l,e
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld b,h
    ld c,l
    ld hl,sp+23
    ld a,c
    ld [hli],a
    ld a,b
    ld [hli],a
    inc bc
    ld a,c
    ld [hli],a
    ld [hl],b
    jp $4383
ActorEnd:

SECTION "Clear actor cell", ROMX[$43bb], BANK[1]
Clear:
    ld hl,sp+23
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hli]
    xor $80
    ld b,a
    ld a,[hl]
    xor $80
    jp Fits
ClearEnd:

SECTION "Actor two sided lines", ROMX[$4664], BANK[1]
ActorLine:
    ld hl,sp+11
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,12
    add hl,de
    ld a,[hli]
    ld b,a
    ld a,[hli]
    ld c,a
    inc a
    jp z,Reject
    ld a,[hl]
    and 3
    jp nz,Reject
    REPT 2
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add $c5
        ld h,a
        ld a,[hli]
        xor $80
        ld d,a
        ld a,[hl]
        xor $80
        ld e,a
        ld hl,sp+8
        ld a,[hl]
        xor $80
        cp d
        jr nc,:+
        ld a,d
        xor $80
        ld [hl],a
:
        inc hl
        ld a,[hl]
        xor $80
        cp d
        jr c,:+
        ld a,d
        xor $80
        ld [hl],a
:
        inc hl
        ld a,[hl]
        xor $80
        cp e
        jr c,:+
        ld a,e
        xor $80
        ld [hl],a
:
        ld b,c
    ENDR
    ; Reject a drop over three units before considering the next line.
    ld hl,sp+8
    ld a,[hli]
    xor $80
    ld b,a
    ld a,[hli]
    xor $80
    ld c,a
    ld a,b
    sub c
    cp 4
    jp nc,Reject
    ld a,[hl]
    xor $80
    sub b
    jp c,Reject
    ld hl,sp+4
    cp [hl]
    jp c,Reject
    ld hl,sp+6
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hl]
    xor $80
    ld c,a
    ld a,b
    sub c
    jp c,$480e
    cp 4
    jp c,$480e
    jp Reject
ActorLineEnd:

SECTION "Actor fit test", ROMX[$4824], BANK[1]
Last:
    ld hl,sp+8
    ld a,[hli]
    xor $80
    ld b,a
    inc hl
    ld a,[hl]
    xor $80
Fits:
    sub b
    jr c,Reject
    ld hl,sp+4
    cp [hl]
    jr c,Reject
    ld hl,sp+6
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hl]
    xor $80
    ld c,a
    ld a,b
    sub c
    jr c,.pass
    cp 4
    jr nc,Reject
.pass
    ld a,1
    jp $4891
Reject:
    xor a
    jp $4891
LastEnd:
