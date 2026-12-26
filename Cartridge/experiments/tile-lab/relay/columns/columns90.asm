; Only secondary grid hits enter these sections. Each pass owns a different
; set of 20 perspective rays. The final pass uses the normal switch and
; foreground path, with the background reduced just before switch painting.
DEF Phase EQU $d6f0
DEF Remaining EQU $d43f
DEF Angles EQU $d42b
DEF Fractions EQU $d6c0
DEF CallBank EQU $3ea7
DEF Levels EQU LOG2_N

SECTION "Grid batch", ROMX[$4400], BANK[1]
Batch:
    xor a
    ld [Phase],a
    ld hl,$4600
.next
    ; The raster uses the rounded bearing for orientation and sky. The
    ; crossing kernel gets an additional two fractional bits per sample.
    ld de,Angles
    call .copy
    ld de,Fractions
    call .copy
    push hl
    ld a,[Phase]
    ld b,a
    ld a,(1<<Levels)-1
    sub b
    ld [Remaining],a
    ld e,115
    ld hl,$4098
    call CallBank
    pop hl
    ld a,[Remaining]
    and a
    jr z,.final
    push hl
    ; Color packing, relief, then the shared tile writer. Bake the
    ; camera-dependent deck once. No actor or switch work here.
    ld e,234
    ld hl,$718b
    call CallBank
    ld e,236
    ld hl,$627d
    call CallBank
    ld a,[Phase]
    and a
    jr nz,.deckReady
    ld e,236
    ld hl,$5f24
    call CallBank
.deckReady
    ld e,118
    ld hl,$4000
    call CallBank
    ld e,116
    ld hl,Fold
    call CallBank
    ld hl,Phase
    inc [hl]
    pop hl
    jr .next
.final
    ld a,1
    ret
.copy
    REPT 20
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ret
SelectFine:
    ld c,l
    ldh a,[$ffa8]
    add LOW(Fractions)
    ld l,a
    ld h,HIGH(Fractions)
    ld h,[hl]
    ld l,c
    ld b,[hl]
    inc h
    ld c,[hl]
    jp $4205
BatchEnd:
    ASSERT @ <= $4600

SECTION "Last pass",ROMX[$47c0],BANK[2]
Last:
    call $4000
    ld a,[$d602]
    cp 20
    ret nz
    ld hl,Fold
    ld e,116
    jp CallBank
LastEnd:
    ASSERT @ <= $4800

; Bank 116. 24 compact palette/flip pages, attribute-to-page lookup and
; two VRAM tile-to-slot pages, then code. The upper half holds pair IDs
; and attributes. Uniform cells bypass ALL quantization.
SECTION "Binary reduction", ROMX[$5b00],BANK[3]
Fold:
    ld a,1
    ld [$4000],a
    ld a,[Phase]
    ; Saving the left depth in each group restores two 4px occlusion
    ; lanes when the rightmost pass returns to the sprite compositor.
    cp (1<<(Levels-1))-1
    call z,.saveDepth
    ld a,[Phase]
    ; Phase is zero-based. Save on a 0 bit and join on every trailing 1.
    ld b,$a4
    REPT Levels
        rrca
        jp nc,.save
        push af
        push bc
        call .join
        pop bc
        pop af
        inc b
        inc b
        inc b
        inc b
    ENDR
    ; Full 16-bit increments must cross $c1ff into the last two lanes.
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
    ; This frame borrowed the stationary raw-ray pages. Invalidate the
    ; corresponding epoch tags before another mode can ever use them.
    ld hl,$a100
    xor a
.clean
    REPT 16
        ld [hli],a
    ENDR
    cp l
    jr nz,.clean
.exit
    xor a
    ld [$4000],a
    ret
.saveDepth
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
    ret
.save
    ld d,b
    ld e,0
    ld hl,$d000
    call .plane
    ld hl,$d200
    inc d
    ld e,0
    call .plane
    jp .exit
.plane
    ld b,14
.row
    REPT 20
        ld a,[hli]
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
    jr nz,.row
    ret
.join
    ld c,0
    ld de,$d000
.loop
    ld a,[bc]
    ld l,a
    ld a,[de]
    cp l
    jr nz,.mix
    set 1,b
    set 1,d
    ld a,[bc]
    ld l,a
    ld a,[de]
    res 1,b
    res 1,d
    cp l
    jr z,.next
.mix
    push bc
    ; Translate the two hardware cells into a 12-bit pair index.
    set 1,b
    ld a,[bc]
    ld l,a
    ld h,$58
    ld a,[hl]
    ld h,$59
    bit 7,a
    jr z,.left
    inc h
.left
    res 1,b
    ld l,a
    ld a,[bc]
    ld b,l
    ld l,a
    ld l,[hl]
    res 7,b
    ld h,b
    ld b,[hl]
    set 1,d
    ld a,[de]
    ld l,a
    ld h,$58
    ld a,[hl]
    ld h,$59
    bit 7,a
    jr z,.right
    inc h
.right
    res 1,d
    ld c,a
    ld a,[de]
    ld l,a
    ld l,[hl]
    res 7,c
    ld h,c
    ld c,[hl]
    ld a,b
    rrca
    rrca
    ld h,a
    and $c0
    or c
    ld l,a
    ld a,h
    and 15
    or $60
    ld h,a
    ld a,[hl]
    ld [de],a
    set 4,h
    set 1,d
    ld a,[hl]
    ld [de],a
    res 1,d
    pop bc
.next
    inc c
    inc e
    ld a,e
    and 31
    cp 20
    jp nz,.loop
    ld a,e
    add 12
    ld c,a
    ld e,a
    jr nc,.check
    inc b
    inc d
.check
    bit 0,d
    jp z,.loop
    cp $c0
    jp c,.loop
    ret
FoldEnd:
    ASSERT @ <= $6000

; This private raster runs only on a grid hit. Every plane was already
; sampled relative to the 4-unit origin. Skip the legacy cardinal snap
; and keep the target sector in C through the two comparison tests.
SECTION "Grid intersections",ROMX[$419f],BANK[4]
Cross:
    ld h,$d7
    ldh a,[$ffa5]
    ld l,a
    ld a,[hli]
    ld e,a
    ld a,[hli]
    ldh [$ffa6],a
    ld a,[hli]
    ldh [$ffa7],a
    ld a,[hli]
    ldh [$ffaf],a
    ld c,a
    ld a,l
    ldh [$ffa5],a
    ldh a,[$ffab]
    ld d,a
    ld hl,$5f61
    add hl,de
    ld a,[hl]
    ldh [$ffa3],a
    ld a,c
    cp 253
    jp nc,$426f
    ldh a,[$ffa4]
    ld e,a
    ld l,a
    ld h,$d9
    ld b,[hl]
    ld l,c
    ld a,[hl]
    cp b
    jr nz,.ceiling
    dec h
    ld a,[hl]
    ld l,e
    ld b,[hl]
    sub b
    ld l,c ; riser projection needs the far floor in HL
    jp nz,$4214
    ld a,c
    ldh [$ffa4],a
    jr Cross
.ceiling
    ld l,e
    jp $41ec
CrossEnd:
    ASSERT @ <= $41ec
