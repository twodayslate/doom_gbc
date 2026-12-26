; Diagnostic overlay for the v90 shared map. Work inside unreachable
; material pages. Only the edge pass accepts mixed wall and floor tiles.
; Column z is inverse projected at build time. Use neighboring depths for
; the sign of the screen-space derivative. Neighboring wall faces with
; different axes and large depth discontinuities cannot define a slope.
SECTION "Intercept", ROMX[$4003], BANK[1]
    jr Begin
SECTION "Far", ROMX[$405b], BANK[1]
Begin:
    jp Slope
Both:
    call Edge
    jp Slope
EdgeOnly:
    call Edge
    jp Ready
    ASSERT @ <= $406b
SECTION "Wall slopes", ROMX[$49cb], BANK[1]
Slope:
    ld c,0
.column
    ld h,$d4
    ld a,c
    add $e0
    ld l,a
    ld a,[hli]
    and $7f
    jr z,.next
    ; x=19 has no following sample. An unoriented joint stays flat.
    ld b,a
    ld a,c
    cp 19
    jr z,.flat
    ld a,[hld]
    sub [hl]
    add 10
    cp 21
    jr nc,.flat
    cp 9
    jr c,.growing
    cp 12
    jr c,.flat
    ld d,$40 ; decreasing projected distance to horizon to the right
    jr .plane
.growing
    ld d,$20
    jr .plane
.flat
    ld d,0
.plane
    ld a,b
    srl a
    add $cb
    ld l,a
    ld a,$46
    adc 0
    ld h,a
    ld a,[hl]
    cp 56
    jr nc,.next
    call DrawPair
.next
    inc c
    ld a,c
    cp 20
    jr nz,.column
Ready:
    ld hl,$d000
    ld e,14
    jp $4005
SlopeEnd:
    ASSERT SlopeEnd <= $4a1b
SECTION "Two strips", ROMX[$4acb], BANK[1]
DrawPair:
    ; D=0 flat, $20 positive dy/dx, $40 negative dy/dx.
    ld b,a
    and 7
    ld e,a
    ld a,d
    or a
    jr z,.phase
    ld a,e
    and 6
    add 8
    ld e,a
    ld a,d
    cp $40
    jr nz,.phase
    set 4,e
.phase
    ld a,b
    and $38
    add a
    add a
    ld b,a
    add $e0
    ld l,a
    ld a,$d0
    adc 0
    ld h,a
    ld a,l
    add c
    ld l,a
    call Mark
    ld a,$c0
    sub b
    add c
    ld l,a
    ld h,$d0
    set 5,e
    jp Mark
PairEnd:
    ASSERT PairEnd <= $4b1b
SECTION "Mark", ROMX[$48cb], BANK[1]
Mark:
    set 1,h
    ld a,[hl]
    cp 2
    ret z
    ld a,[hl]
    and $78
    ret nz
    res 1,h
    ld a,[hl]
    sub 48
    cp 80
    ret nc
    ; Bank-zero 0..31 are aliases for shared tiles. Flip Y above eye.
    ld a,e
    and 31
    ld [hl],a
    bit 5,e
    ret z
    set 1,h
    set 6,[hl]
    ret
MarkEnd:
    ASSERT MarkEnd <= $491b
SECTION "Refine boundary", ROMX[$52cb], BANK[1]
Edge:
    ld c,0
.column
    ld a,c
    add $e0
    ld l,a
    ld h,$d4
    ld a,[hl]
    and $7f
    jr z,.next
    srl a
    add $cb
    ld l,a
    ld a,$53
    adc 0
    ld h,a
    ld a,[hl]
    cp 56
    jr nc,.next
    ld b,a
    and $38
    add a
    add a
    add $e0
    ld l,a
    ld a,$d0
    adc 0
    ld h,a
    ld a,l
    add c
    ld l,a
    ld a,b
    and 7
    add 32
    ld b,a
    call Fit
.next
    inc c
    ld a,c
    cp 20
    jr nz,.column
    ret
Reverse:
    ld a,b
    xor 7
    ld b,a
    set 6,b
    ret
EdgeEnd:
    ASSERT EdgeEnd <= $531b
SECTION "Boundary phase", ROMX[$55cb], BANK[1]
Fit:
    ld a,[hl]
    ld d,a
    set 1,h
    ld a,[hl]
    and 15
    cp 9
    jr nz,.steel
    ld a,d
    cp $5a
    jr z,.brown
    cp $5b
    jr z,.flipBrown
    cp $5d
    jr z,.bright
    cp $6d
    ret nz
    call Reverse
.bright
    set 3,b
.brown
    ld a,1
.write
    bit 6,b
    jr z,.direct
    or 64
    res 6,b
.direct
    ld [hl],a
    res 1,h
    ld [hl],b
    ret
.flipBrown
    call Reverse
    jr .brown
.steel
    cp 13
    ret nz
    ld a,d
    cp $58
    jr z,.flip
    cp $5e
    jr z,.gray
    cp $60
    ret nz
.gray
    ld a,5
    jr .write
.flip
    call Reverse
    jr .gray
FitEnd:
    ASSERT FitEnd <= $561b
