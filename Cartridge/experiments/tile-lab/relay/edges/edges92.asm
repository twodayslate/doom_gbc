; Grid bank 115. This copy of the caster only runs on the first map.
; Use the unused tail of its multi-map material directory. Do not
; change the live caster, the portal bounds or the sprite depth record.
DEF Flags EQU $d6d4
DEF OldHi EQU Flags+20
SECTION "Grid lower walls",ROMX[$5600],BANK[1]
Init:
    xor a
    ld hl,Flags
    REPT 20
        ld [hli],a
    ENDR
    ldh [$ffa8],a
    ret
Near:
    ldh a,[$ffa1]
    ld [OldHi],a
    jp $46ea
Rise:
    ; Use the original two-band codes beside a liquid. The shoreline
    ; pass needs both samples, including dry halves at a sloping edge.
    ldh a,[$ffa4]
    add $60
    ld l,a
    ld h,$57
    ldh a,[$ffaf]
    ldh [$ffa4],a
    pop af  ; delta saved at $421b before painting the near floor
    bit 0,[hl]
    jp nz,$4224
    ; A = positive rise in units of eight. C = material and crest.
IF RISERS
    ld h,$57
    cp 3
    jr c,.bucket
    inc h
    cp 7
    jr c,.bucket
    inc h
.bucket
    ldh a,[$ffaf]
    ld l,a
    ld c,[hl]
ELSE
    cp 5
    ld c,18
    jr c,.low
    ld c,42
.low
ENDC
    jp $424f

; Called only from the upward portal. Match 4715's monotone clip.
; Codes >=16 in the raw post are exclusive to visible riser bands.
Emit:
    ; The original water-adjacent codes (3,11,27) are all odd.
    bit 0,c
    jp nz,$4715
    ld b,a
    ldh a,[$ffa0]
    cp b
    jr c,.below
    jr z,.below
    ld b,a
    ld a,c
    and $38
    ld c,a
.below
    ldh a,[$ffa1]
    sub b
    ret c
IF CONTOURS
    jr nz,.face
    ; Recover a sub-band step only inside the near floor painted
    ; at THIS crossing. Never overwrite a previously retired post.
    ldh a,[$ffa0]
    cp b
    ret nc
    ld a,[OldHi]
    cp b
    ret z
    ret c
    ld a,c
    and $38
    or 6
    ld c,a
    ld a,1
    jr .draw
.face
ELSE
    ret z
ENDC
    ld e,a
    ld a,b
    ldh [$ffa1],a
    ld a,e
.draw
    ld e,b
    ld b,a
    ldh a,[$ffa8]
    add LOW(Flags)
    ld l,a
    ld h,HIGH(Flags)
    ld [hl],1
IF CONTOURS
    ; Depth bin plus biased height selects a fractional crest.
    bit 1,c
    jr z,.ready
    bit 2,c
    jr nz,.ready
    ld a,b
    dec a
    jr nz,.phase
    ld a,c
    or 7
    ld c,a
    jr .ready
.phase
    ldh a,[$ffaf]
    ld l,a
    ld h,$d8
    ldh a,[$ffa2]
    add 12
    ld d,a
    ld a,[hl]
    sub d
    cp 10
    jr nc,.ready
    rrca
    ld d,a
    and 7
    add $5a
    ld h,a
    ld a,d
    and $80
    ld d,a
    ldh a,[$ffa3]
    or d
    ld l,a
    ld a,[hl]
    add c
    ld c,a
.ready
ENDC
    ldh a,[$ffa9]
    add e
    ld l,a
    ldh a,[$ffaa]
    adc 0
    ld h,a
    ld a,c
    ld [hli],a
    dec b
    ret z
    and $38
IF CONTOURS
    dec b
    jr z,.toe
.body
    ld [hli],a
    dec b
    jr nz,.body
.toe
    or 5
    ld [hl],a
    ret
ELSE
    jp $47b2
ENDC
CasterEnd:
    ASSERT @ <= $5700

SECTION "Grid pack dispatch",ROMX[$41b5],BANK[4]
Dispatch:
    ld a,[$c2ff]
    cp 9
    ld a,$42
    jp nz,$4000
    ld a,[$d602]
    cp 20
    jr nz,.other
    ld a,[$c196]
    and a
    jr nz,.other
    ld e,116
    ld hl,Pack
    jp $3ea7
.other
    ld e,249
    ld hl,$4315
    jp $3ea7
DispatchEnd:
    ASSERT @ <= $4200

SECTION "Post packer",ROMX[$4100],BANK[2]
Pack:
    ld e,0
.next
    ld h,$d4
    ld a,e
    add $a8
    ld l,a
    ld a,[hl]
    add $d8
    ld l,a
    ld h,$4c
    ld b,[hl]
    ld a,e
    add LOW(Flags)
    ld l,a
    ld h,HIGH(Flags)
    ld c,[hl]
    ld h,$d4
    ld a,e
    add a
    add $80
    ld l,a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,3
    bit 4,h
    jr z,.src
    ld a,1
.src
    ld [$4000],a
    ld d,$d0
    ld a,c
    and a
    jp nz,.marked
    ; Use the unrolled single.asm loop on plain posts. Expand the marked
    ; variant separately to keep all extra tests out of ordinary posts.
    FOR marked,2
        IF marked
.marked
        ENDC
        FOR y,14
            IF y==10
                ; From row ten, deck tiles get their perspective from
                ; the writer. Normalize ordinary floor to a deck tag
                ; before the shoreline sweep. Preserve its palette bit.
                set 5,b
            ENDC
            ld a,[hli]
            IF marked
                ld c,a
                or [hl]
                and $f0
                jr nz,.join{d:y}
                ld a,c
            ENDC
            swap a
            or [hl]
            inc hl
            ld c,a
            ld a,[bc]
            ld [de],a
            IF y>=8
                set 1,d
                ld [de],a
                res 1,d
            ENDC
            IF marked
                jr .advance{d:y}
.join{d:y}
                ; Six bits per half. Store a pair index in the parallel
                ; attribute plane. Tag 142 survives the relief pass.
                ld a,[hli]
                push hl
                ld l,a
                ld a,c
                rrca
                rrca
                ld h,a
                and $c0
                or l
                ld l,a
                ld a,h
                and 15
                or $60
                ld h,a
                ld a,[hl]
                pop hl
                set 1,d
                ld [de],a
                res 1,d
                ld a,142
                ld [de],a
.advance{d:y}
            ENDC
            IF y % 2 == 0
                set 5,e
            ELIF y < 13
                ld a,e
                add 32
                ld e,a
            ENDC
            IF y==7
                inc d
            ENDC
        ENDR
        IF marked
            jp .advanceColumn
        ELSE
.advanceColumn
            ld a,e
            sub $a0-1
            ld e,a
            cp 20
            jp nz,.next
            xor a
            ld [$4000],a
            ret
        ENDC
    ENDR
PackEnd:
    ASSERT @ <= $4cd8

SECTION "Riser writer",ROMX[$4500],BANK[3]
Edge:
    cp 142
    jr z,.special
    cp 137
    jp nc,$4484
    jp $446e
.special
    set 1,d
    ld a,[de]
    res 1,d
    ld c,a
    ld b,$46
    sla c
    ret nc
    inc b
    ret
EdgeEnd:

; The original sky pass leaves DE = relief_floor, D400..13 = 255.
; 144..147 need neighbors, 148 needs floor paint. Scan 20 live cells, skipping row
; padding. As soon as a shore is possible, run the original rule for
; this row and those below it. Never skip a prior wet row's history.
SECTION "Sparse relief",ROMX[$606a],BANK[5]
Relief:
    ld hl,$d100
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
    jp c,.row
    ret
.neighbor
    ; Only accelerate the uniform interior of a full dry or wet tile.
    ; Any join, incomplete neighbor or mixed tile uses the existing LUT.
    cp b
    jp nz,$61fc
    and a
    jr z,.solid
    cp 3
    jp nz,$61fc
.solid
    ld a,c
    add 144
    inc l
    cp [hl]
    jr nz,.restore
    dec l
    ld a,l
    add 32
    ld l,a
    ld a,c
    add 144
    cp [hl]
    jr nz,.back
    ld a,l
    sub 32
    ld l,a
    push de
    and 31
    ld e,a
    ld d,$d4
    ld a,[de]
    sub l
    cp 2
    jr nc,.remember
    xor c
    and 1
    jr nz,.slow
.remember
    ld a,c
    and 1
    add l
    add 32
    ld [de],a
    pop de
    ld a,c
    and a
    ret
.slow
    pop de
    jp $61fc
.restore
    dec l
    jp $61fc
.back
    ld a,l
    sub 32
    ld l,a
    jp $61fc
ReliefEnd:
    ASSERT @ <= $61fc
