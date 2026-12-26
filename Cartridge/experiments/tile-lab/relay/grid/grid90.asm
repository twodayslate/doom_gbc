; Grid path in bank 20. See build_grid90.py for the three patch sites.
; Guard/strip scratch is available between the paired miss and Relay's write.
DEF FanBank EQU $d440
DEF FanPage EQU $d441
DEF FanBase EQU $d442
DEF PhasePage EQU $d443

SECTION "Route", ROMX[$4000], BANK[1]
Route:
    ld a,[$c196]
    and a
    jr nz,.live
    ld a,[$c2ff]
    cp 9
    jr nz,.live
    ld a,[$c2fe]
    and a
    jr nz,.live
    ; 8x8 cells per page. Compute the 37-wide top-level index.
    ld a,[$c184]
    add a
    ld a,[$c185]
    rla
    cp 23
    jr nc,.live
    ld l,a
    ld h,0
    ld c,l
    ld b,h
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,bc
    add hl,hl
    add hl,hl
    add hl,bc
    ld a,[$c182]
    add a
    ld a,[$c183]
    rla
    cp 37
    jr nc,.live
    ld c,a
    add hl,bc
    add hl,hl
    ld bc,$4800
    add hl,bc
    ld a,[hli]
    and a
    jr z,.live
    push af
    ld b,[hl]
    push bc
    ld a,[$d600]
    cp $7d
    jr nz,.copy
    ld a,[$d602]
    cp 20
    jr z,.ready
.copy
    ld hl,Image
    ld de,$d600
    ld b,KernelEnd-Kernel
.transfer
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.transfer
.ready
    pop bc
    ld h,b
    ld a,[$c184]
    add a
    and 224
    ld l,a
    ld a,[$c182]
    rrca
    rrca
    and 28
    or l
    ld l,a
    pop af
    call ReadCell
    ld a,b
    and a
    jp nz,GridHit
.live
    ld e,232
    ld hl,$7e9c
    jp $3ea7

SECTION "Camera", ROMX[$4100], BANK[1]
GridHit:
    ; BC = panorama bank and aligned pointer table ID, DE = origin.
    ld a,b
    ld [FanBank],a
    ld a,c
    rrca
    ld b,a
    and $80
    ld [FanBase],a
    ld a,b
    and $3f
    or $40
    ld [FanPage],a
    ld a,[$c182]
    sub d
    ld l,a
    ld h,$69
    ld b,[hl]
    ld a,[$c184]
    sub e
    ld l,a
    inc h
    ld a,[hl]
    add b
    ld [PhasePage],a
    ld a,[$d525]
    cp $80
    jr nz,.prepared
    ld e,234
    ld hl,$7345
    call $3ea7
.prepared
    ld a,[$c1af]
    ld l,a
    ld h,$6d
    ld a,[hl]
    ldh [$ff9a],a
    ld a,LOW(MATERIAL)
    ld [$d428],a
    ld a,HIGH(MATERIAL)
    ld [$d429],a
    ; Distances are sampled on 4-unit centers. Retain the 9th bit for
    ; unambiguous signed differences through the 1024-unit wrap.
    FOR axis,2
        ld a,[$c182+axis*2]
        ld l,a
        ld a,[$c183+axis*2]
        ld h,a
        inc hl
        inc hl
        ld a,l
        and $fc
        ldh [$ffac+axis],a
        srl h
        rr l
        srl h
        rr l
        ld a,l
        and 1
        ld [Frac+1+axis*FracGap],a
        srl h
        rr l
        ld a,l
        add axis
        ld [Origin+1+axis*OriginGap],a
    ENDR
    ; The on-axis plane calculation above already accounts for subcell
    ; phase, so disable the old cardinal-ray rounding correction.
    ld a,255
    ldh [$ffb6],a
    ld e,232
    ld hl,$4098
    call $3ea7
    ld a,1
    ret
    ASSERT @ <= $4200

SECTION "Select", ROMX[$4200], BANK[1]
Select:
    ; L is the player's exact bearing for this ray. Only the selection
    ; of its sector path uses the displaced, quantized bearing.
    ld h,$6b
    ld b,[hl]
    inc h
    ld c,[hl]
    push bc
    ld a,[PhasePage]
    ld h,a
    ld a,[FanBase]
    or [hl]
    ld l,a
    ld a,[FanPage]
    ld h,a
    xor a
    ld [$4000],a
    ld a,[FanBank]
    jp Fetch

SECTION "Kernel image", ROMX[$4300], BANK[1]
Image:
LOAD "Grid kernel", WRAMX[$d600], BANK[2]
Kernel:
    ; The harmless prefix and the bank byte at D602 identify this kernel.
    ; Entering the native path restores its own D600 image automatically.
    ld a,l
    ld a,20
    call $37ed
    jp Select
ReadCell:
    call $37ed
    ld a,[hli]
    ld b,a
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld d,a
    ld e,[hl]
    ld a,20
    jp $37f4
Fetch:
    call $37ed
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,$d700
    ld b,$b4
.copy
    ld a,[hli]
    ld [de],a
    inc e
    inc e
    inc e
    ld a,[hli]
    cp 126
    jr nc,.last
    ld c,a
    ld a,[bc]
    rra
    jr c,.shutter
    ld a,c
    ld [de],a
    inc e
    jr .copy
.shutter
    ld a,c
    ldh [$ff9d],a
    ld a,253
    jr .store
.last
    or $80
.store
    ld [de],a
    ld a,e
    and $fc
    ldh [$ff9c],a
    pop bc
    ld a,c
    call $37ed
    ld e,0
    ld c,0
Project:
    ld a,[de]
    bit 0,a
    jr nz,YPlane
Origin:
    sub 0
    bit 7,a
    jr nz,Frac.negative
    add a
Frac:
    sub 0
    jr nc,.done
    ld a,1
    jr .done
.negative
    add a
    ld l,a
    ld a,[Frac+1]
    sub l
.done
    ld l,a
    ld h,b
    xor a
    jr Pair
YPlane:
    ; The axis flag is absorbed into the patched origin.
    DEF OriginGap EQU @-Origin
    sub 0
    bit 7,a
    jr nz,.negative
    add a
    DEF FracGap EQU @-Frac
    sub 0
    jr nc,.done
    ld a,1
    jr .done
.negative
    add a
    ld l,a
    ld a,[Frac+FracGap+1]
    sub l
.done
    ld l,a
    ld a,b
    add 2
    ld h,a
    ld a,16
Pair:
    inc e
    ld [de],a
    dec e
    ld a,[hl]
    cp c
    jr nc,.ordered
    ld a,c
.ordered
    ld c,a
    ld [de],a
    inc e
    inc e
    inc h
    ld a,[hl]
    ld [de],a
    inc e
    ld a,[de]
    cp 253
    jr nc,.finished
    inc e
    jr Project
.finished
    cp 254
    jr nz,.back
    dec e
    dec e
    dec e
    ld a,255
    ld [de],a
.back
    ld a,232
    jp $37f4
KernelEnd:
ENDL
    ASSERT KernelEnd-Kernel < 256

SECTION "Grid or native", ROMX[$7fd9], BANK[2]
Branch:
    ; Called on a miss in the existing stationary bearing cache. The
    ; original continuation saves short raw intersections for turns.
    ld a,[$d602]
    cp 20
    jr z,.grid
    ldh a,[$ffc3]
    or a
    jp z,$4123
    jp $411c
.grid
    call $d600
    jp $414e
BranchEnd:
