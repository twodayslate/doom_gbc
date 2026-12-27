; 40 rays. Merge native surface tags between packing and texturing.
; $7f24 is the only return from the Hangar private packer and DE
; still points to the RAM bank register there. The rest of the episode
; uses its own, unmodified packer.
SECTION "Packed pair",ROMX[$7f24],BANK[3]
PairExit:
    ld a,1
    ld [de],a
    ld hl,Combine
    ld e,110
    jp FarCall
PairExitEnd:
    ASSERT @ <= $8000

SECTION "One material pass",ROMX[$5500],BANK[4]
Combine:
    ld a,[PassIndex]
    and a
    jp nz,.right
    ; Retain one depth value for each of the twenty left-hand rays.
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
    ld hl,$d000
    ld de,$a400
    ld b,14
.left
    ; Remap vertical riser pairs through the existing 134-entry list.
    ; These normalized codes stay private to the compositor.
    REPT 20
        ld a,[hli]
        cp 142
        call z,.riseLeft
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
    jp nz,.left
    jr .exit
.riseLeft
    push hl
    dec l
    set 1,h
    ld l,[hl]
    ld h,$5a
    ld a,[hl]
    pop hl
    ret
.exit
    xor a
    ld [$4000],a
    ret
.right
    ld de,$d000
    ld bc,$a400
.row
    ; Skip identical tags. A zero in the merge table leaves the entire
    ; textured tile intact, including deck orientation and wall seams.
    REPT 20
        ld a,[de]
        ld l,a
        ld a,[bc]
        cp l
        call nz,.different
        inc c
        inc e
    ENDR
    ld a,e
    add 12
    ld e,a
    ld c,a
    jr nc,.check
    inc b
    inc d
.check
    bit 0,d
    jp z,.row
    cp $c0
    jp c,.row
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
    ld hl,$a100
    xor a
.invalidate
    REPT 16
        ld [hli],a
    ENDR
    cp l
    jr nz,.invalidate
    jp .exit
.different
    ; A = left tag, L = right tag. Both classes refer to ROM data.
    ld h,$5b
    ld l,a
    ld h,[hl]
    ld a,[de]
    cp 142
    jr nz,.pair
    set 1,d
    ld a,[de]
    res 1,d
    push hl
    ld l,a
    ld h,$5a
    ld a,[hl]
    pop hl
.pair
    ld l,a
    ld a,[hl]
    and a
    ret z
    set 1,d
    ld [de],a
    res 1,d
    ld a,142
    ld [de],a
    ret
CombineEnd:
    ASSERT @ <= $5a00
