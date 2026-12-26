; Joint cache only. The old search still verifies the exact live scene.
; The depth and clip stream must stay in a single 16 KiB bank.
Transfer:
    ld a,242
    call .map
    call Search
    call .restore
    ret nz
    ld a,3
    ld [$4000],a
    call .record
    ld hl,$d441
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ; Restore 20 face codes and their paired world distances. The face
    ; stores an axis bit and the exact 7-bit projection bin used by v90.
    ; A zero face is the non-terminal case and carries explicit distance.
    ld de,$c1b8
    ld bc,$d4e0
.depth
IF DEF(DIFFERENCES)
    ; High then low nibble. Each delta advances the previous face's depth
    ; bin. Zero switches to an absolute byte, mandatory in the first lane.
    ; The immediate lives in this kernel's writable copy in WRAM2.
    bit 0,c
    jr nz,.odd
    ld a,[hli]
    ld [.odd+1],a
    swap a
    jr .delta
.odd
    ld a,0
.delta
    and 15
    jr z,.raw
    sub 8
    push hl
    ld h,b
    ld l,c
    dec l
    add [hl]
    pop hl
    jr .ready
.raw
ENDC
    ld a,[hli]
.ready
    ld [bc],a
    inc c
    and a
    jr nz,.face
    ld a,[hli]
    jr .expand
.face
    and 127
    cp 64
    jr c,.expand
    sub 64
    add a
    add 64
    cp 128
    jr c,.expand
    sub 128
    add a
    add 128
.expand
    push bc
    ld c,0
    add a
    rl c
    add a
    rl c
    ld [de],a
    inc de
    push af
    ld a,c
    ld [de],a
    inc de
    pop af
    ld [de],a
    inc de
    ld a,c
    ld [de],a
    inc de
    pop bc
    ld a,c
    cp $f4
    jr nz,.depth
    ld de,$d4c0
    ld b,20
    call .copy
    ld de,$d4a8
    ld c,$bc
    call .runs
    call .restore
    call .record
    ld de,$a700
    ld c,20
    call .runs
    ; Each block is literal, or points backward at bytes in an earlier
    ; literal from this bank. No recursive decoding or per-frame history.
.blocks
    call .restore
    call .record
    ld a,[hli]
    and a
    jr z,.done
    bit 7,a
    jr nz,.reference
    ld b,a
    call .copy
    jr .blocks
.reference
    and 127
    push af
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    pop af
    push hl
    add hl,bc
    ld b,a
    call .copy
    pop hl
    jr .blocks
.done
    call .restore
    xor a
    ret
.copy
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.copy
    ret
.runs
    ld a,[hli]
    ld b,a
    and 15
    inc a
    push bc
    push af
    ld a,b
    swap a
    and 15
    bit 6,d
    jr z,.count
    ld b,a
    add a
    add a
    add b
.count
    pop bc
.run
    ld [de],a
    inc e
    dec b
    jr nz,.run
    pop bc
    ld a,e
    cp c
    jr nz,.runs
    ret
