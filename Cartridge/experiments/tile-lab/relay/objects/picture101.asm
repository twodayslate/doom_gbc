; Only rapid_objects takes this branch. The precise projector and all
; cache fills still use the original routines. All addresses in bank 241.
SECTION "Flat pose call",ROMX[$5a54],BANK[1]
Redirect:
    jp Lookup
RedirectEnd:

SECTION "Pose size map",ROMX[$5573],BANK[1]
Sizes:
    ds 200                    ; linker fills this from bank 240
SizesEnd:
    ASSERT @ <= $5642

SECTION "Flat pose cache key",ROMX[$5880],BANK[1]
Lookup:
    ; Divide the depth by four. Use the general projector outside
    ; 112..911 where the existing size bins may not align or be valid.
    ld hl,sp+11
    ld a,[hli]
    ld c,a
    ld a,[hl]
    rrca
    rr c
    rrca
    rr c
    and $3f
    jr nz,.miss
    ld b,a
    ld a,c
    sub 28
    cp 200
    jr nc,.miss
    ld c,a
    ld hl,Sizes
    add hl,bc
    ld b,[hl]                 ; size

    ld hl,sp+28
    ld a,[hl]                 ; kind
    cp 6
    jr nc,.static
    ld c,a
    add a
    add c
    add a
    ld c,a
    ld hl,sp+46
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hl]                 ; pose
    add c
    jr .slot
.static
    add 30
.slot
    ld c,a                    ; index
    xor b
    and 15
    add a
    add a
    add a
    ld l,a
    ld h,$d7
    ld a,[hli]
    cp c
    jr nz,.miss
    ld a,[hli]
    cp b
    jp z,Found
.miss
    ld hl,sp+46               ; restore the displaced prologue
    ld a,[hli]
    jp $5a57
LookupEnd:
    ASSERT @ <= $5900

SECTION "Flat pose hit",ROMX[$5922],BANK[1]
Found:
    ; Entry +2 holds the three-byte ROM description, packed shape,
    ; signed x adjustment and signed foot adjustment.
    ld e,l
    ld d,h
    inc l
    inc l
    inc l
    ld a,[hl]
    and a
    jr z,.raw
    ld c,a
    ld hl,sp+21
    ld [hl],b                 ; key = size
    ld hl,sp+0
    REPT 3
        ld a,[de]
        ld [hli],a
        inc e
    ENDR
    inc e
    REPT 2
        ld a,[de]
        inc e
        ld b,a
        add a
        sbc a
        ld d,a                ; sign extension
        ld a,[hl]
        add b
        ld [hli],a
        ld a,[hl]
        adc d
        ld [hli],a
        ld d,$d7
    ENDR
    ld a,c
    swap a
    and 15
    ld b,a
    add a
    add a
    add a
    ld [hli],a                ; width
    xor a
    ld [hli],a
    ld a,c
    and 15
    ld c,a
    swap a
    ld [hli],a                ; height
    ld [hl],0
    ld hl,sp+13
    ld a,b
    ld [hli],a
    ld [hl],c
    jp $5a72
.raw
    ld hl,sp+16
    ld [hl],1
    jp $5a72
FoundEnd:
    ASSERT @ <= $59b5
