; SM83, only for the v90 joint directory. Keep both map hooks stable.
; $443b dispatch pushes AF (map bank) then BC (stream CPU address).
SECTION "Decoder", ROMX[$503b], BANK[1]
Hit:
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
Checked:
    ASSERT Checked == $5051
    ; Neutralize the existing ramp. Projection has already applied light.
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

; DE60..DEFF is dormant deck scratch. Map once per row and allow PCM
; to interrupt between rows. BC scans tokens. DE walks the tile plane.
; Horizontal and vertical copies read already decoded map cells in WRAM.
Reader:
    di
    ld [$2000],a
    ld a,1
    ld [$3000],a
    ld a,[bc]
    inc bc
    ld [$de60+.local+1-Reader],a
.next
    ld a,[bc]
    inc bc
    cp $e0
    jr nc,.extra
    ld l,a
.local
    ld h,0
.fetch
    ld a,457-256
    ld [$2000],a
    ld a,[hl]
    ld [de],a
    set 1,d
    inc h
    ld a,[hl]
    ld [de],a
    res 1,d
    ld a,[$d4f8]
    ld [$2000],a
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
    ld a,[$d4f8]
    ld [$2000],a
    ld a,1
    ld [$3000],a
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
    ASSERT ReaderEnd-Reader <= 160
    ASSERT @ <= $513b
