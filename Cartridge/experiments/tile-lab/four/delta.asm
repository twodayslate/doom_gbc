; Measurement only, v90. Called before the ordinary shared lookup.
; Cache directory in bank 498. First 256 slots for the starting turn,
; second 256 for neighboring positions. Compare the complete pose and
; every sector floor/ceiling before substituting a background.
SECTION "Lookup", ROMX[$443b], BANK[1]
Lookup:
    ld a,[$c196]
    and a
    jp nz,Miss
    ld a,[$c197]
    ld l,a
    ld h,0
    ld a,[$c182]
    cp $40
    jr nz,.other
    ld a,[$c183]
    cp 7
    jr nz,.other
    ld a,[$c184]
    cp $50
    jr nz,.other
    ld a,[$c185]
    cp 6
    jr z,.slot
.other
    inc h
    ld a,[$c182]
    add l
    ld l,a
    ld a,[$c184]
    add l
    ld l,a
    ld a,[$c521]
    add l
    ld l,a
.slot
    push hl
    REPT 4
      add hl,hl
    ENDR
    ld a,h
    add $10
    ld b,a
    ld c,l
    ld hl,13
    push hl
    ld hl,$de60
    push hl
    ld de,Upper
    call $1516
    pop hl
    ld a,[$de68]
    and a
    jp z,Miss
    push hl
    ld hl,$de60
    ld de,$c182
    ld c,4
.xy
    ld a,[de]
    cp [hl]
    jr nz,.reject
    inc hl
    inc de
    dec c
    jr nz,.xy
    FOR reg, 0, 4
        IF reg==0
            ld a,[$c197]
        ELIF reg==1
            ld a,[$c1af]
        ELIF reg==2
            ld a,[$c2d9]
        ELSE
            ld a,[$c521]
        ENDC
        cp [hl]
        jr nz,.reject
        inc hl
    ENDR
    pop de
    ld a,[hli]
    push af
    ld a,[hli]
    ld c,a
    ld b,[hl]
    inc hl
    push bc
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld de,$c500
    call Heights
    jr nz,.discard
    ld de,$c501
    call Heights
    jp z,Hit
.discard
    pop bc
    pop af
    jr Miss
.reject
    pop hl
    bit 0,h
    jr z,Miss
    inc l
    jr .slot
Miss:
    ld hl,$d000
    jp $4003
Heights:
    push de
    push bc
    ld hl,85
    push hl
    ld hl,$de60
    push hl
    ld de,Upper
    call $1516
    pop hl
    ld bc,85
    add hl,bc
    ld b,h
    ld c,l
    pop hl
    push bc
    ld de,$de60
    ld bc,8
.compare
    ld a,[de]
    cp [hl]
    jr nz,.end
    add hl,bc
    inc de
    ld a,e
    cp $b5
    jr nz,.compare
.end
    pop bc
    ret
Upper:
    db 242,0,$c0
    ASSERT @ <= $453b

SECTION "Decode", ROMX[$503b], BANK[1]
Hit:
    ; WRAM deck scratch is free for shared tiles. Keep the interrupt
    ; hold to one row by restoring the mapped bank between rows.
    ld hl,Reader
    ld de,$de60
    ld b,ReaderEnd-Reader
.install
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.install
    pop bc
    pop af
    ld de,$d000
    call $de60
    ; The desktop light ramp is baked into tile selection.
    ld a,[$c2fb]
    or a
    ret z
    xor a
    ld [$c2fb],a
    ld a,$a8
    ldh [$ff68],a
    ld hl,BaseLight
    ld b,8
.light
    ldh a,[$ff41]
    bit 1,a
    jr nz,.light
    ld a,[hli]
    ldh [$ff69],a
    dec b
    jr nz,.light
    ret
BaseLight:
    dw 2*1057,4*1057,6*1057,9*1057

; Each bank shares its two 255-entry codebook pages over a group of
; spatially or angularly adjacent views. $ff escapes to two literal bytes.
Reader:
    ld h,$7e
.row
    di
    push af
    ld [$2000],a
    ld a,1
    ld [$3000],a
.cell
    ld a,[bc]
    inc bc
    cp $ff
    jr z,.literal
    ld l,a
    ld a,[hl]
    ld [de],a
    set 1,d
    inc h
    ld a,[hl]
    dec h
.finish
    ld [de],a
    res 1,d
    inc e
    ld a,e
    and 31
    cp 20
    jr nz,.cell
    xor a
    ld [$3000],a
    ld a,249
    ld [$2000],a
    ei
    ld a,e
    add 12
    ld e,a
    jr nc,.test
    inc d
.test
    ld a,d
    cp $d1
    jr nz,.more
    ld a,e
    cp $c0
    jr z,.done
.more
    pop af
    jr .row
.done
    pop af
    ret
.literal
    ld a,[bc]
    inc bc
    ld [de],a
    set 1,d
    ld a,[bc]
    inc bc
    jr .finish
ReaderEnd:
    ASSERT ReaderEnd-Reader <= 160
    ASSERT @ <= $513b
