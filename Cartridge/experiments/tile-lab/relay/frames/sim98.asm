; WRAM4 holds six Shot records at $dde0 and ten at $dd00.
; In detect, idx - count is 0..15 even if idx crossed a page. Keep
; the surrounding loop and its poll_frame calls exactly where they were.
SECTION "View projectile", ROMX[$585c], BANK[1]
ViewShot:
    ld hl,sp+32
    ld a,[hl]
    ld hl,sp+5
    sub [hl]
    ld c,a
    add a
    add a
    add a
    ld h,$dd
    cp 48
    jr nc,.extension
    add $e0
    jr nc,.index
    inc h
    jr .index
.extension
    sub 48
.index
    ld e,a
    ld d,h
    add 5
    ld l,a
    ld a,[hl]
    and a
    jp z,$5cca
    ld hl,sp+9
    ld a,c
    ld [hli],a
    ld a,$80
    ld [hli],a
    ld a,e
    ld [hli],a
    ld [hl],d
    jp $58ac
ViewShotEnd:
    ASSERT @ <= $58ac

; List every non-fog live slot in ascending ID order. BC holds
; scan index and captured count. DE points to the caller's list.
SECTION "Missile list", ROMX[$6802], BANK[2]
List:
    ld hl,sp+0
    ld d,h
    ld e,l
    ld hl,$dde5
    ld bc,0
.check
    ld a,[hld]
    and a
    jr z,.next
    ld a,[hl]
    cp 41
    jr nc,.next
    ld a,b
    ld [de],a
    inc de
    inc c
.next
    inc b
    ld a,b
    cp 6
    jr z,.extension
    cp 16
    jr z,.end
    ld a,l
    add 9
    ld l,a
    jr nc,.check
    inc h
    jr .check
.extension
    ld hl,$dd05
    jr .check
.end
    jp $6859
ListEnd:
    ASSERT @ <= $6859

; Rescan after damage, because explosions can allocate slots mid-tic.
; Only the sticky redraw bit and the presence bit survive this pass.
SECTION "Live missiles", ROMX[$68fb], BANK[2]
Live:
    ld a,[$ccf7]
    and $80
    ld b,a
    ld hl,$dde5
    ld de,9
    ld c,6
.check
    ld a,[hld]
    and a
    jr z,.next
    ld a,[hl]
    cp 41
    jr c,.found
.next
    add hl,de
    dec c
    jr nz,.check
    ld a,h
    cp $de
    jr nz,.store
    ld hl,$dd05
    ld c,10
    jr .check
.found
    inc b
.store
    ld a,b
    ld [$ccf7],a
    jp $694b
LiveEnd:
    ASSERT @ <= $694b

; Difference is ~(thing - camera). The range [-1024,1023] is
; invariant under complement. Its biased 4-bit bin is inverted.
; Both axes share a single final complement. Each six-byte Thing
; starts even, so INC L cannot wrap on the low byte of x or y.
MACRO Bin
    ld a,[\1]
    scf
    sbc [hl]
    inc l
    ld b,a
    ld a,[\1+1]
    sbc [hl]
    inc hl
    add 4
    cp 8
    jr nc,\2
    rl b
    rla
ENDM

SECTION "Select", ROMX[$5b9c], BANK[3]
Select:
    ld h,d
    ld l,e
    ld de,$dc00
.next
    ld a,[$ddc0]
    cp l
    jr nz,.visit
    ld a,[$ddc1]
    cp h
    jp z,.done
.visit
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    push hl
    push bc
    ld h,b
    ld l,c
    add hl,hl
    add hl,bc
    add hl,hl
    ld a,h
    add $d0
    ld h,a
    Bin $c182,.reject
    push af
    Bin $c184,.pop
    swap a
    ld c,a
    pop af
    or c
    cpl
    ; All 16 pages of actor_bins have the same low address.
    add $87
    ld c,a
    ld a,[$ddc3]
    adc 0
    ld b,a
    ld a,[bc]
    and a
    jr z,.reject
    ld c,a
    ld a,[$c2ff]
    cp 5
    jr c,.keep
    ld a,[hli]
    cp 6
    jr nc,.object
    ld a,[hl]
    and a
    jr nz,.keep
    jr .small
.object
    cp 20
    jr z,.barrel
    sub 10
    cp 3
    jr c,.keep
.small
    bit 1,c
    jr z,.reject
    jr .keep
.barrel
    bit 7,[hl]
    jr nz,.reject
    bit 2,c
    jr z,.reject
.keep
    ld a,e
    cp 192
    jr c,.save
    pop bc
    pop hl
    ld bc,97
    ret
.save
    pop bc
    ld a,c
    ld [de],a
    inc e
    ld a,b
    ld [de],a
    inc e
    pop hl
    jp .next
.pop
    pop af
.reject
    pop bc
    pop hl
    jp .next
.done
    ld b,0
    ld c,e
    srl c
    ret
SelectEnd:
    ASSERT @ <= $5c58
