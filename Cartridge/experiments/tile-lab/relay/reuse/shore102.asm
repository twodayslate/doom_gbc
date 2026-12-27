; Phase-specific DE points at the floor. Only 20 of 32 bytes are live.
SECTION "Sky and shore",ROMX[$602f],BANK[1]
Relief:
    push de
    ld hl,$d000
    ld de,$598b
    ld bc,$9402
.sky
    REPT 2
        ld a,[hli]
        cp b
        jr nz,:+
        dec l
        ld a,[de]
        ld [hli],a
:
        inc e
    ENDR
    ld a,l
    and 31
    cp 20
    jr nz,.sky
    dec c
    jr z,.zero
    ld l,$20
    ld e,$ab
    jr .sky
.zero
    ld hl,$d400
    ld a,255
    REPT 20
        ld [hli],a
    ENDR
    pop de
    ; Recheck every row. Skipping an empty row does not touch history.
    ; History entries carry the target row in their high bits.
    ld hl,$d100
.reset
    ld bc,$0590
.scan
    REPT 10
        ld a,[hli]
        sub c
        cp b
        jr c,.found
    ENDR
    ; L within the row is now 10 or 20. Only 10 has bit 1 set.
    bit 1,l
    jr nz,.scan
    ld a,l
    add 12
    ld l,a
    cp 192
    ret z
    ld a,e
    add 32
    ld e,a
    jr nc,.scan
    inc d
    jr .scan
.found
    ld a,l
    and $e0
    ld l,a
.row
    ld b,255
    FOR side,2
.part{d:side}
        REPT 5
            ld a,[hl]
            sub 144
            ld c,a
            cp 4
            call c,.neighbor
            jr nz,:+
            ld a,[de]
            ld [hl],a
            IF side
                inc h
                inc h
                set 5,[hl]
                dec h
                dec h
            ENDC
:
            ld b,c
            inc l
            inc de
        ENDR
        ld a,l
        and 31
        cp 5+10*side
        jp z,.part{d:side}
    ENDR
    ld a,e
    add 12
    ld e,a
    jr nc,.nowrap
    inc d
.nowrap
    ld a,l
    add 12
    ld l,a
    cp 192
    jp c,.reset
    ret
.neighbor
    ; B = west, C = center. A non-shore neighbor substitutes the center.
    cp b
    jr z,.same
    ld a,b
    cp 4
    jp c,$61fc
    ld a,c
.same
    and a
    jr z,.solid
    cp 3
    jp nz,$61fc
.solid
    add 144
    inc l
    cp [hl]
    jr nz,.restore
    dec l
    ; With dry west, center and east, every north/south pair maps to dry.
    ld a,c
    and a
    jr z,.remember
    ; Wet west, center and east only need the south input to be wet.
    ld a,l
    cp 160
    jr nc,.remember
    add 32
    ld l,a
    ld a,[hl]
    ld b,a
    ld a,l
    sub 32
    ld l,a
    ld a,b
    cp 147
    ; West is either identical to center or clipped to it.
    ld b,c
    jp nz,$61fc
.remember
    ld b,l
    ld a,l
    and 31
    ld l,a
    ld h,$d4
    ld a,c
    and 1
    add b
    add 32
    ld [hl],a
    ld l,b
    ld h,$d1
    ld a,c
    and a
    ret
.restore
    dec l
    jp $61fc
ReliefEnd:
    ASSERT @ <= $61fc
