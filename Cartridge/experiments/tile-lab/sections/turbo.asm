; Stage an exact count of map stream bytes in SRAM3, then keep the common
; dictionary mapped while expanding each row. No map history to maintain.
; A700..A8FF and A900..A9E5 are disposable between the depth and
; actor passes. Keep the monster collision pages at AA00 intact.
SECTION "Staging install", ROMX[$444d], BANK[1]
Install:
    ld a,3
    ld [$4000],a
    ld hl,Reader
    ld de,$a900
    ld b,(ReaderEnd-Reader+22)/23
.copy
    REPT 23
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    dec b
    jr nz,.copy
    pop hl
    pop af
    ld de,$a700
    jp Begin
Relight:
    xor a
    ld [$4000],a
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

    ASSERT @ <= $44ea

SECTION "Decoder", ROMX[$503b], BANK[1]
    jp Install
    ds $504e-@,0
Begin:
    call $a900
    ASSERT @ == $5051
    jp Relight
Reader:
    di
    ld [$2000],a
    ld a,1
    ld [$3000],a
    ld a,[hli]
    ld b,a
    swap a
    and 15
    add a
    add $48
    ld [$a900+.local+1-Reader],a
    ld a,[hli]
    ld c,a
    ld a,b
    and 15
    jr z,.stage
    ld b,a
.part
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.part
.stage
    REPT 8
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    dec c
    jr z,.prepared
    ld a,c
    and 7
    jr nz,.stage
    xor a
    ld [$3000],a
    ld a,249
    ld [$2000],a
    ei
    ld a,[$d4f8]
    di
    ld [$2000],a
    ld a,1
    ld [$3000],a
    jr .stage
.prepared
    ld bc,$a700
    ld de,$d000
    jr .row
.next
    ld a,[bc]
    inc bc
    cp $e0
    jr nc,.extra
    ld l,a
.local
    ld h,0
.fetch
    ld a,[hl]
    ld [de],a
    set 1,d
    inc h
    ld a,[hl]
    ld [de],a
    res 1,d
.finish
    inc e
.test
    ld a,e
    and 31
    cp 20
    jr nz,.next
    xor a
    ld [$3000],a
    ld a,249
    ld [$2000],a
    ei
    ld a,e
    add 12
    ld e,a
    jr nc,.end
    inc d
.end
    ld a,d
    cp $d1
    jr nz,.more
    ld a,e
    cp $c0
    ret z
.more
    di
    ld a,1
    ld [$3000],a
.row
    ld a,457-256
    ld [$2000],a
    jr .next
.extra
    cp $e8
    jr nc,.special
    add a
    sub $58
    ld h,a
    ld a,[bc]
    inc bc
    ld l,a
    jr .fetch
.special
    jr nz,.run
    ld a,[bc]
    inc bc
    ld [de],a
    set 1,d
    ld a,[bc]
    inc bc
    ld [de],a
    res 1,d
    jr .finish
.run
    push bc
    cp $f4
    jr c,.above
    sub $f3
    ld hl,-1
    jr .copy
.above
    sub $e8
    ld hl,-32
.copy
    add hl,de
    ld b,a
.loop
    ld a,[hl]
    ld [de],a
    set 1,d
    set 1,h
    ld a,[hli]
    ld [de],a
    res 1,d
    res 1,h
    inc e
    dec b
    jr nz,.loop
    pop bc
    jr .test
ReaderEnd:
    ASSERT ReaderEnd-Reader <= 230
    ASSERT Reader+230 <= $513b
