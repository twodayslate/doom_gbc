; One cache per subray pass. The old guard scratch ($d444..$d47a)
; holds a separate five-byte record for each of the eleven profiles.
; The source is an earlier column's already painted prefix, which
; remains intact until packing. Never share clipping or depth metadata.
SECTION "Reset door strips", ROMX[$5ee6], BANK[1]
Reset:
    ld hl,$d448
    ld de,5
    ld b,11
    ld a,$ff
.clear
    ld [hl],a
    add hl,de
    dec b
    jr nz,.clear
    jp $5600
ResetEnd:
    ASSERT @ <= $5f00

; v116 shortened the floor dispatcher, leaving space before $4c60.
SECTION "Reuse door strips", ROMX[$4bf4], BANK[1]
Probe:
    ld e,a
    ldh a,[$ffa0]
    and a
    jr nz,.paint
    ldh a,[$ffa1]
    cp 28
    jr nz,.paint
    ldh a,[$ffb4]
    rrca
    sub 4
    ld l,a
    ld h,$d4
    ld a,e
    cp [hl]
    jr nz,.miss
    inc l
    ldh a,[$ffa3]
    cp [hl]
    jr nz,.back
    inc l
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    ld a,[hl]
    cp $ff
    jr z,.invalid
    ldh [$ffa0],a
    and a
    ret z
    ld h,b
    ld l,c
    ld b,a
    ldh a,[$ffa9]
    ld e,a
    ldh a,[$ffaa]
    ld d,a
.copy
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.copy
    ret
.invalid
    dec l
    dec l
    dec l
.back
    dec l
.miss
    ld [hl],e
    inc l
    ldh a,[$ffa3]
    ld [hli],a
    ldh a,[$ffa9]
    ld [hli],a
    ldh a,[$ffaa]
    ld [hli],a
    push hl
    call .paint
    pop hl
    ldh a,[$ffa0]
    ld [hl],a
    ret
.paint
    ld a,e
    add a
    sbc a,a
    ld d,a
    jp $4612
ProbeEnd:
    ASSERT @ <= $4c60

; Use the existing fractional projection for Shared Tiles as well as
; Geometry, retaining the regular four-tic cadence for collision. Keep
; C = mode for the wait/open checks that resume at $738c.
SECTION "Redraw sliding leaves", ROMX[$7370], BANK[1]
Redraw:
    ld hl,sp+16
    ld c,[hl]
    ld a,c
    cp 4
    jr nc,.skip
    ld hl,$c1a6
    ld a,[hl]
    and a
    jr nz,.skip
    call Enabled
    jr nz,.skip
    ld [hl],2
.skip
    ld a,c
    jr $738c
RedrawEnd:
    ASSERT @ <= $738c

; Leave Geometry's original redraw behavior intact on every map.
; Only the Hangar's Shared path has the new live lift projection.
SECTION "Check live shutter support", ROMX[$7fe9], BANK[1]
Enabled:
    ld a,[$c2fe]
    and a
    jr nz,.yes
    ld a,[$c2ff]
    sub 9
    ret nz
    ld a,[$c196]
    and a
    ret
.yes
    xor a
    ret
EnabledEnd:
    ASSERT @ <= $8000

; The first fractional tick still has a closed collision portal. Test
; flags before using DOOR_MODE as inactive sectors can hold stale data.
; $4547 and $4570 retain FFaf=FD for closed-plane sector selection.
SECTION "Closed moving leaf", ROMX[$428f], BANK[1]
Initial:
    ldh a,[$ff9d]
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,$c503
    add hl,de
    bit 3,[hl]
    ldh a,[$ff9d]
    ld l,a
    jr z,.fixed
    call $4547
    jr .sill
.fixed
    ld b,0
    call $4570
.sill
    ld c,6
    jr $42f4
InitialEnd:
    ASSERT @ <= $42bc
