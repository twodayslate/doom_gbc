; Diagnostic dual-bearing compositor. These ROMX bank numbers select patch
; sections only. The Python linker checks each free span in the native ROM.
DEF bearing EQU $d42b
DEF secondary EQU $d43f
DEF mode EQU $c2ff
DEF bcall EQU $3ea7
SECTION "Dual pass", ROMX[$4150],BANK[1] ; bank 234, alignment gap
Pair:
    ld a,[$c2fe] ; geometry only
    ld [secondary],a
    ld hl,.old
    ld a,[mode]
    cp 9
    jr nz,.normal
    ; Ray angles for source, sky and wall strips are 4-pixel centers.
    ; Stationary state, relief travel and game yaw stay unchanged.
    ld a,1
    ld [secondary],a
    ld hl,.minus
    call .table
    call .source
    call $718b ; pack_fast_color
    ld e,236
    ld hl,$73e6 ; relief, deck, wall strips and shared writer
    call bcall
    ld hl,.plus
    xor a
    ld [secondary],a
.normal
    call .table
    call .source
    jp $7b5c
.source
    ld e,232
    ld hl,$7e9c
    jp bcall
.table
    ld de,bearing
    ld b,20
.loop
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.loop
    ret
.old
    db 225,227,230,233,236,239,242,246,250,254,2,6,10,14,17,20,23,26,29,31
.minus
    db 225,227,229,232,235,238,241,245,249,253,1,5,9,13,16,20,23,26,28,30
.plus
    db 226,228,230,233,236,240,243,247,251,255,3,7,11,15,18,21,24,27,29,31
PairEnd:

SECTION "Save left", ROMX[$4253],BANK[2] ; bank 249, writer padding
Exit:
    jp z,.output
    cp $b0
    jp nz,$4172
    ret
.output
    ld a,[secondary]
    and a
    jr nz,.left
    ld e,255
    ld hl,Blend
    jp bcall
.left
    ld a,3
    ld [$4000],a
    ld hl,$d000
    ld de,$a300
    call .plane
    ld hl,$d200
    ld de,$a500
    call .plane
    ld hl,$c1b8
    ld de,$a6c0
    ld b,20
.z
    ld a,[hli]
    ld [de],a
    inc e
    ld a,[hli]
    ld [de],a
    inc e
    inc hl
    inc hl
    dec b
    jr nz,.z
    xor a
    ld [$4000],a
    ret
.plane
    ld b,14
.row
    REPT 4
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ld a,e
    and 31
    cp 20
    jr nz,.row
    ld a,l
    add 12
    ld e,a
    ld l,a
    jr nc,.same
    inc d
    inc h
.same
    dec b
    jr nz,.row
    ret
ExitEnd:

SECTION "Merge",ROMX[$7b90],BANK[3] ; bank 255, verified unused tail
Blend:
    ld a,3
    ld [$4000],a
    ; The right pass wrote two equal depths per tile. Restore each left
    ; 4-pixel depth lane and keep the corresponding right lane intact.
    ld hl,$a6c0
    ld de,$c1b8
    ld b,20
.depth
    ld a,[hli]
    ld [de],a
    inc de
    ld a,[hli]
    ld [de],a
    inc de
    inc de
    inc de
    dec b
    jr nz,.depth
    ld hl,$a300
    ld de,$d000
Compare:
    ld a,[de]
    cp [hl]
    jr z,.next
    ld c,a
    ld b,[hl]
    rlca
    rlca
    rlca
    xor b
    add a
    push hl
    ld l,a
    ld h,$7d
    ld a,[hli]
    cp b
    jr nz,.miss
    ld a,[hl]
    cp c
    jr nz,.miss
    ; Verify both full attributes before publication, including VRAM,
    ; reflections and palette. A hash collision cannot invent an edge.
    inc h
    dec l
    ld a,d
    sub $2b
    ld b,a
    ld c,e
    ld a,[bc]
    cp [hl]
    jr nz,.miss
    inc l
    set 1,d
    ld a,[de]
    cp [hl]
    jr nz,.different
    inc h
    ld a,[hld]
    ld [de],a
    res 1,d
    ld a,[hl]
    ld [de],a
    jr .miss
.different
    res 1,d
.miss
    pop hl
.next
    inc l
    inc e
    ld a,e
    and 31
    cp 20
    jr nz,Compare
    ld a,e
    add 12
    ld l,a
    ld e,a
    jr nc,.same
    inc h
    inc d
.same
    ld a,d
    cp $d1
    jr c,Compare
    ld a,e
    cp $c0
    jr c,Compare
    xor a
    ld [$4000],a
    ret
BlendEnd:
