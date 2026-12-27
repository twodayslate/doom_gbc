; Exact 64-unit use trace for axis-aligned segments. Entered only by
; use(0) and use(1). Weapon traces remain at the original entry point.
DEF FarCall EQU $3ea7
DEF X EQU $c182
DEF Y EQU $c184
DEF Yaw EQU $c197
DEF Sine EQU $4800
DEF Pointer EQU $4900

SECTION "Axis action trace",ROMX[$4144],BANK[1]
Aim:
    ld a,[$c196]
    and a
    jp nz,Fallback
    ld a,[$c2ff]
    cp 9
    jp nz,Fallback
    ld a,7
    ldh [$ff70],a
    ld a,[$c280]
    and a
    jr nz,.scan
    ld a,255
    ret
.scan
    ld d,a
    ld e,255
    ld b,65
    ld c,0
    ; B = max eligible integer distance + 1. The first result wins ties.
    ; C = index into NEAR_ACTIONS. D = remaining lines, E = best line id.
.loop
    ld h,$d7
    ld l,c
    ld a,[hl]
    push bc
    push de
    call Intersect
    pop de
    pop bc
    cp 255
    jr z,Fallback
    cp b
    jr nc,.next
    cp 17
    jr c,.accept
    push bc
    push de
    push af
    call Visible
    and a
    jr z,.reject
    pop af
    pop de
    pop bc
.accept
    ld b,a
    ld h,$d7
    ld l,c
    ld e,[hl]
.next
    inc c
    dec d
    jr nz,.loop
    ld a,e
    ret
.reject
    pop af
    pop de
    pop bc
    jr .next

Fallback:
    ld de,64
    push de
    xor a
    push af
    inc sp
    ld e,254
    ld hl,$4191
    call FarCall
    add sp,3
    ret

; Read a signed 16-bit delta from the current trigger coordinate.
MACRO Delta
    ld a,[\1]
    ld e,a
    ld a,[hli]
    sub e
    ld e,a
    ld a,[\1+1]
    ld d,a
    ld a,[hli]
    sbc d
    ld d,a
ENDM
; Accept half-extents -64..64 and reject non-axes to the old scanner.
MACRO Extent
    ld a,[hli]
    ld \1,a
    add 64
    cp 129
    jr nc,.unsupported
    ld a,\1
    add a
    sbc a,a
    cp [hl]
    jr nz,.unsupported
    inc hl
ENDM

Intersect:
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    push hl
    ld a,h
    add $d4
    ld h,a
    Extent c
    Extent b
    ld a,c
    and a
    jr z,.vertical
    ld a,b
    and a
    jr nz,.unsupported
    ; For a horizontal wall exchange the axes and reverse the
    ; direction of the extent so the winding test stays identical.
    sub c
    ld b,a
    ld a,[Yaw]
    ld c,a
    ld a,64
    sub c
    ld c,a
    pop hl
    call Origin
    Delta X
    push de
    Delta Y
    ld h,d
    ld l,e
    pop de
    jr .normal
.unsupported
    pop hl
    ld a,255
    ret
.vertical
    pop hl
    ld a,[Yaw]
    ld c,a
    call Origin
    Delta X
    push de
    Delta Y
    pop hl
.normal
    ; HL = distance on the normal axis, DE = tangent displacement,
    ; B = signed half-extent, C = bearing in this local frame.
    ld a,b
    and a
    jp z,Miss
    ld a,c
    add 64
    xor b
    bit 7,a
    jp nz,Miss
    bit 7,b
    jr z,.front
    xor a
    sub b
    ld b,a
    call Negate
.front
    ld a,h
    and a
    jp nz,Miss
    ld a,l
    cp 65
    jp nc,Miss
    ; A 64-unit trace plus an extent of 64 cannot reach outside
    ; [-128,128]. Keep a byte of headroom before doubling the delta.
    ld a,d
    inc a
    cp 2
    jp nc,Miss
    bit 7,c
    jr z,.positive
    xor a
    sub e
    ld e,a
    ld a,0
    sbc d
    ld d,a
.positive
    push de
    ld d,l
    ld h,HIGH(Pointer)
    ld l,c
    ld a,[hl]
    inc h
    ld h,[hl]
    ld l,a
    ld a,[hli]
    ld e,a
    and a
    jr z,.outside
    cp d
    jr c,.outside
    ld a,l
    add d
    ld l,a
    jr nc,:+
    inc h
:
    ; Twice the integer tangent offset, plus one if it had a remainder.
    ; This preserves both inclusive integer endpoint tests.
    ld c,[hl]
    pop hl
    add hl,hl
    ld a,l
    sub c
    ld l,a
    ld a,h
    sbc 0
    ld h,a
    bit 7,h
    call nz,Negate
    ld a,h
    and a
    jr nz,Miss
    ld a,b
    add a
    cp l
    jr c,Miss
    ; Divide (d*64) by normal speed. Handle d==speed separately.
    ld a,d
    cp e
    jr nz,.divide
    ld a,64
    ret
.divide
    ld b,0
    REPT 6
        add a
        sla b
        cp e
        jr c,:+
        sub e
        inc b
:
    ENDR
    ld a,b
    ret
.outside
    pop hl
Miss:
    ld a,65
    ret

Origin:
    add hl,hl
    ld a,h
    add $d0
    ld h,a
    ret
Negate:
    xor a
    sub l
    ld l,a
    ld a,0
    sbc h
    ld h,a
    ret

; Call the live sight and clearance test using the very same endpoint
; (12 units before the hit) as the original 32-bit trace.
Visible:
    sub 12
    ld b,a
    ld a,[Yaw]
    call Offset
    ld hl,Y
    ld a,[hli]
    ld h,[hl]
    ld l,a
    add hl,de
    push hl
    ld a,[Yaw]
    add 64
    call Offset
    ld hl,X
    ld a,[hli]
    ld h,[hl]
    ld l,a
    add hl,de
    push hl
    ld e,238
    ld hl,$4f3b
    call FarCall
    add sp,4
    ret
Offset:
    ld l,a
    ld h,HIGH(Sine)
    ld c,[hl]
    ld a,c
    bit 7,c
    jr z,:+
    xor a
    sub c
:
    ld e,a
    ld d,0
    ld h,b
    ld l,0
    REPT 8
        add hl,hl
        jr nc,:+
        add hl,de
:
    ENDR
    add hl,hl
    add hl,hl
    ld e,h
    bit 7,c
    ret z
    xor a
    sub e
    ld e,a
    sbc a,a
    ld d,a
    ret
AimEnd:
    ASSERT @ <= Sine
