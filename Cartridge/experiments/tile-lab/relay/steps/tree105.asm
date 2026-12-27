; Bank 251. The saved prefix must be valid for the entire 128x128 cell.
; Keep using copy_rom ($155e) for atomic upper-bank reads and PCM safety.
; SP+0 cell x, 2 cell y, 4 node, 6 tree, 8 uniform, 9 partition
; (x,y,dx,dy,children), 21 side, 22 product, 26..31 scratch, 38 wx, 40 wy.
SECTION "Player and actor sector lookup", ROMX[$4408], BANK[1]
Tree:
    add sp,-32
    ld hl,sp+38
    ld a,[hli]
    and $80
    ld c,a
    ld a,[hli]
    ld b,a
    ld a,[hli]
    and $80
    ld e,a
    ld d,[hl]
    ld hl,sp+0
    ld a,c
    ld [hli],a
    ld a,b
    ld [hli],a
    ld a,e
    ld [hli],a
    ld [hl],d
    ld hl,$cdf2
    ld a,[hli]
    cp c
    jr nz,.cold
    ld a,[hli]
    cp b
    jr nz,.cold
    ld a,[hli]
    cp e
    jr nz,.cold
    ld a,[hli]
    cp d
    jr nz,.cold
    ld a,[hli]
    ld b,[hl]
    bit 7,b
    jp nz,.return
    ld c,a
    ld hl,sp+4
    ld [hli],a
    ld [hl],b
    ld hl,sp+8
    ld [hl],0
    jr .tree
.cold
    ld hl,sp+8
    ld [hl],1
.tree
    ld a,[$c196]
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add l
    ld e,a
    ld d,0
    ld hl,$40ab
    add hl,de
    ld d,h
    ld e,l
    ld hl,sp+6
    ld a,e
    ld [hli],a
    ld a,d
    ld [hli],a
    ld a,[hl]
    and a
    jr z,.part
    inc de
    inc de
    inc de
    ld hl,sp+4
    ld a,[de]
    ld [hli],a
    inc de
    ld a,[de]
    ld [hl],a
.next
    ld hl,sp+5
    bit 7,[hl]
    jp nz,.leaf
.part
    ld hl,sp+4
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,12
    push hl
    ld hl,sp+11
    push hl
    call $155e
    ld hl,sp+13
    ld a,[hli]
    or [hl]
    jr z,.vertical
    inc hl
    ld a,[hli]
    or [hl]
    jp nz,.diagonal

    ; Horizontal. side = (p.y - wy > 0) XOR (dx < 0).
    ld hl,sp+40
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld hl,sp+11
    ld a,[hli]
    sub c
    ld e,a
    ld a,[hl]
    sbc b
    ld d,a
    or e
    jr nz,.nonzero
    ld d,$80
.nonzero
    ld hl,sp+14
    ld a,[hl]
    xor d
    cpl
    rlca
    and 1
    ld hl,sp+21
    ld [hl],a
    ld hl,sp+11
    ld a,[hli]
    and $80
    ld c,a
    ld b,[hl]
    ld hl,sp+2
    jr .same

.vertical
    ; side = (wx - p.x <= 0) XOR (dy < 0), with a degenerate
    ; zero-length partition always selecting child zero.
    ld hl,sp+9
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld hl,sp+38
    ld a,[hli]
    sub c
    ld e,a
    ld a,[hl]
    sbc b
    ld d,a
    or e
    jr nz,.sign
    ld d,$80
.sign
    ld hl,sp+15
    ld a,[hli]
    or [hl]
    jr z,.side
    ld a,[hl]
    xor d
    rlca
    and 1
.side
    ld hl,sp+21
    ld [hl],a
    ld a,c
    and $80
    ld c,a
    ld hl,sp+0
.same
    ld a,[hli]
    cp c
    jr nz,.child
    ld a,[hl]
    cp b
    jr nz,.child
.cut
    ld hl,sp+8
    ld a,[hl]
    and a
    jr z,.child
    ld [hl],0
    call .save
.child
    ld hl,sp+21
    ld a,[hl]
    ld hl,sp+17
    and a
    jr z,.take
    inc hl
    inc hl
.take
    ld a,[hli]
    ld b,[hl]
    ld hl,sp+4
    ld [hli],a
    ld [hl],b
    jp .next
.leaf
    ld hl,sp+8
    ld a,[hl]
    and a
    call nz,.save
    ld hl,sp+4
    ld a,[hl]
.return
    add sp,32
    ret
.save
    ld hl,sp+2
    ld de,$cdf2
    REPT 6
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    ret

.diagonal
    ; Full signed cross product. No quantization of the partition.
    ld hl,sp+40
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld hl,sp+11
    ld a,[hli]
    sub c
    ld e,a
    ld a,[hli]
    sbc b
    ld d,a
    ld a,[hli]
    ld c,a
    ld b,[hl]
    call .mul
    ld b,h
    ld c,l
    ld hl,sp+22
    ld a,e
    ld [hli],a
    ld a,d
    ld [hli],a
    ld a,c
    ld [hli],a
    ld [hl],b
    ld hl,sp+9
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld hl,sp+38
    ld a,[hli]
    sub c
    ld e,a
    ld a,[hl]
    sbc b
    ld d,a
    ld hl,sp+15
    ld a,[hli]
    ld c,a
    ld b,[hl]
    call .mul
    ld b,h
    ld c,l
    ld hl,sp+22
    ld a,[hli]
    sub e
    ld e,a
    ld a,[hli]
    sbc d
    ld d,a
    ld a,[hli]
    sbc c
    ld c,a
    ld a,[hl]
    sbc b
    ld b,a
    cpl
    rlca
    and 1
    ld hl,sp+21
    ld [hl],a
    ld hl,sp+8
    ld a,[hl]
    and a
    jp z,.child

    ; A safe prefix requires abs(cross) > 128 * (abs(dx)+abs(dy)).
    bit 7,b
    jr z,.abs
    xor a
    sub e
    ld e,a
    ld a,0
    sbc d
    ld d,a
    ld a,0
    sbc c
    ld c,a
    ld a,0
    sbc b
    ld b,a
.abs
    ld a,b
    and a
    jp nz,.child
    push bc
    push de
    ld hl,sp+17
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    call .magnitude
    ld d,b
    ld e,c
    ld a,[hli]
    ld c,a
    ld b,[hl]
    call .magnitude
    ld h,d
    ld l,e
    add hl,bc
    xor a
    srl h
    rr l
    rra
    pop de
    pop bc
    sub e
    ld a,l
    sbc d
    ld a,h
    sbc c
    jp nc,.cut
    jp .child
.magnitude
    bit 7,b
    ret z
    xor a
    sub c
    ld c,a
    ld a,0
    sbc b
    ld b,a
    ret

.mul
    ; Signed DE * BC -> HL:DE. Shift a multiplier bit into carry,
    ; rotate the carry of each addition into the 32-bit accumulator.
    push de
    ld hl,0
    srl d
    rr e
    REPT 16
        jr nc,:+
        add hl,bc
:
        rr h
        rr l
        rr d
        rr e
    ENDR
    ; Remove the two unsigned sign extensions from the high word.
    bit 7,b
    jr nz,.negativeBC
    pop af
    bit 7,a
    ret z
    jr .subtract
.negativeBC
    push de
    ld d,b
    ld e,c
    ld b,h
    ld c,l
    ld hl,sp+2
    ld a,c
    sub [hl]
    ld c,a
    inc hl
    ld a,b
    sbc [hl]
    ld b,a
    ld h,b
    ld l,c
    ld b,d
    ld c,e
    pop de
    pop af
    bit 7,a
    ret z
.subtract
    ld a,l
    sub c
    ld l,a
    ld a,h
    sbc b
    ld h,a
    ret
TreeEnd:
