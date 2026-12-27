; Axis-aligned parallel grilles. The lane distance is invariant as the
; camera advances along the rails. Retain the exact face-end rounding.
DEF Lanes EQU $dd00
DEF Active EQU $ce02
DEF LeftZ EQU $dfd0
DEF RightZ EQU $dfd2
DEF Projected EQU $4900
DEF Lookup EQU $4a00

SECTION "Select axial projection",ROMX[$5200],BANK[1]
Trial:
    xor a
    ld [$a7dc],a
    ld [Active],a
    ld a,[$a780]
    and a
    ret z
    ld a,[$a740]
    cp 6
    jr nz,Skip
    ld a,[$c197]
    and 127
    cp 64
    jr nz,Skip
    ld a,[$c0ba]
    cp 56
    jr nz,Skip
    ld a,[$c2d9]
    cp 253
    jr nz,Skip
    ld a,[$c740]
    cp 253
    jr nz,Skip
    ld a,[$c741]
    cp 13
    jr nz,Skip
    ld hl,$c182
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,-3689
    add hl,de
    ld a,h
    and a
    jr nz,Skip
    ld a,l
    cp 239
    jr nc,Skip
    ld c,a
    ld hl,$c184
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,-1842
    add hl,de
    jr nc,Skip
    ld hl,-2671
    add hl,de
    jr nc,.valid
    ld a,h
    and a
    jr nz,Skip
    ld a,l
    ld h,$53
    ld l,c
    cp [hl]
    jr nc,Skip
.valid
    ldh a,[$ff70]
    push af
    ld a,6
    ldh [$ff70],a
    call Covered
    jr c,.end
    ld e,104
    ld hl,$4100
    call $3ea7
    call Move
.end
    pop af
    ldh [$ff70],a
    xor a
    ld [$4000],a
    inc a
    ret
Skip:
    xor a
    ret
TrialEnd:
    ASSERT @ < $52a0

; A walking camera typically gets one use out of each projection.
; Clip its single layer in place, invalidating the uncut cache first.
SECTION "Covered grille",ROMX[$52a0],BANK[1]
Covered:
    ld a,[$a7db]
    and a
    ret z
    ; For these near-axial bearings the far panel never enters the
    ; foreground. Test the true minimum grille distance against 160.
    ld a,[$c197]
    cp 64
    jr nz,.negative
    ld hl,-2001
    add hl,de
    jr nc,.check
    and a
    ret
.negative
    ld hl,-2512
    add hl,de
    jr c,.check
    and a
    ret
.check
    ld a,1
    ld [$4000],a
    ld hl,$b300
    ld de,$b330
.loop
    ld a,[hli]
    cp 21
    jr c,.uncovered
    ld a,[de]
    cp 40
    jr nc,.uncovered
    inc e
    ld a,l
    cp 40
    jr c,.loop
    ld a,2
    ld [$4000],a
    xor a
    ld [$a780],a
    scf
    ret
.uncovered
    ld a,2
    ld [$4000],a
    and a
    ret
CoveredEnd:
    ASSERT @ <= $5300

SECTION "One-use grille projection",ROMX[$5400],BANK[1]
Move:
    ld a,[$a7db]
    and a
    ret z
    ld a,[Active]
    and a
    ret z
    ld a,[$c1a5]
    and 12
Normal:
    jp z,$0000
    xor a
    ld [$a780],a
    ld [Active],a
    inc a
    ld [$4000],a
    FOR i,40
        ld bc,$b300+i
        ld hl,Lanes+18*i
        call InPlace
    ENDR
    ret
InPlace:
    ld a,[hli]
    or [hl]
    ret z
    dec hl
    ld a,[bc]
    and a
    jr nz,.cut
    inc a
    ld [Active],a
    ret
.cut
    ld d,h
    ld e,l
Cut:
    jp $0000
MoveEnd:
    ASSERT @ <= $5600

SECTION "Atomic profile read",ROMX[$4800],BANK[1]
ReadProfile:
    di
    ld [$2000],a
    ld a,1
    ld [$3000],a
    ld b,7
.loop
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.loop
    ld c,[hl]
    ld a,104
    ld [$2000],a
    xor a
    ld [$3000],a
    ei
    ret
ReadEnd:
    ASSERT $dfd4+ReadEnd-ReadProfile <= $dff8

SECTION "Exact axial projection",ROMX[$4100],BANK[1]
Start:
    ; Use the normal column scratch while the generic projector is idle.
    ld hl,ReadProfile
    ld de,$dfd4
    REPT ReadEnd-ReadProfile
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    xor a
    ld hl,Lanes
    ld b,30
.clear
    REPT 24
        ld [hli],a
    ENDR
    dec b
    jr nz,.clear
    ld c,a
    ld hl,$c184
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld a,[$c197]
    cp 64
    jr nz,.neg
    ; North. Left rail starts at 2160, right at 2352.
    ld hl,-2160
    add hl,de
    ld a,LOW(2352)
    sub e
    ld c,a
    ld a,HIGH(2352)
    sbc d
    ld b,a
    ld a,[$c182]
    ld e,a
    ld a,LOW(3928-1)
    sub e
    jr .dist
.neg
    ld hl,-2160
    add hl,de
    ld b,h
    ld c,l
    ld a,LOW(2352)
    sub e
    ld l,a
    ld a,HIGH(2352)
    sbc d
    ld h,a
    ld a,[$c182]
    sub LOW(3688+1)
.dist
    ld d,a
    ld a,l
    ld [LeftZ],a
    ld a,h
    ld [LeftZ+1],a
    ld a,c
    ld [RightZ],a
    ld a,b
    ld [RightZ+1],a
    ld a,d
    push af
    call Table
    FOR i,20
        ld de,Lanes+18*i
        ld bc,$c1b8+2*i
        call Left
    ENDR
    pop af
    ld b,a
    ld a,238
    sub b
    call Table
    FOR i,20
        ld de,Lanes+18*(39-i)
        ld bc,$c1b8+2*(39-i)
        call Right
    ENDR
    ret
Table:
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld b,h
    ld c,l
    add hl,hl
    add hl,hl
    add hl,bc
    ld a,h
    add HIGH(Lookup)
    ld h,a
    ret
; HL advances two bytes. Invalid entries cannot be on a visible rail.
Left:
    ld a,[hli]
    push af
    ld a,[hli]
    bit 7,a
    jr nz,Off
    push hl
    push de
    and 1
    ld h,a
    ld e,a
    ld hl,sp+5
    ld a,[hl]
    ld l,a
    ld h,e
    ld d,h
    ld e,l
    ld a,[LeftZ]
    add l
    ld l,a
    ld a,[LeftZ+1]
    adc h
    jr Check
Off:
    pop af
    ret
Right:
    ld a,[hli]
    push af
    ld a,[hli]
    bit 7,a
    jr nz,Off
    push hl
    push de
    ld d,a
    ld hl,sp+5
    ld e,[hl]
    push de
    and 1
    ld d,a
    ld a,[RightZ]
    sub e
    ld l,a
    ld a,[RightZ+1]
    sbc d
    ld h,a
    pop de
    bit 1,d
    jr z,.exact
    dec hl
.exact
    ; Positive dz rounds down. With negative dz the projection uses
    ; ceil(z*256/length), then floors the quantized world coordinate.
    ld a,l
    sub 32
    cp 128
    jr c,.long
    bit 2,d
    jr .round
.long
    bit 3,d
.round
    ld a,d
    ld d,0
    jr z,.keep
    inc de
.keep
    and 1
    add d
    ld d,a
    ld a,h
Check:
    and a
    jr nz,Done
    ld a,l
    cp 192
    jr nc,Done
    ld a,d
    and a
    jr nz,.depth
    ld a,e
    cp 3
    jr c,Done
.depth
    ld a,[bc]
    add 4
    ld h,a
    inc bc
    ld a,[bc]
    adc 0
    cp d
    jr c,Done
    jr nz,.read
    ld a,h
    cp e
    jr c,Done
.read
    ld a,l
    and $fc
    rrca
    rrca
    ld l,a
    add a
    add l
    ld l,a
    ld h,HIGH(Projected)
    ; Fetch the seven ink bytes and test the packed presence flag.
    ; The upper MBC5 bit is only set with interrupts disabled.
    pop bc
    ld a,e
    ld [bc],a
    inc bc
    ld a,d
    ld [bc],a
    inc bc
    push bc
    push hl
    ld h,d
    ld l,e
    add hl,hl
    add hl,hl
    add hl,hl
    ld d,b
    ld e,c
    pop bc
    ld a,[bc]
    push af
    inc bc
    ld a,[bc]
    add l
    ld l,a
    inc bc
    ld a,[bc]
    and $7f
    add h
    ld h,a
    pop af
    call $dfd4
    ld a,c
    pop bc
    and a
    jr nz,.ink
    dec bc
    ld [bc],a
    dec bc
    ld [bc],a
    jr Return
.ink
    ld a,1
    ld [Active],a
    jr Return
Done:
    pop de
Return:
    pop hl
    pop af
    ret
StartEnd:
    ASSERT @ <= ReadProfile
