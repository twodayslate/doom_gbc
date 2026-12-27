; The distance is abs(2 * signed(byte - origin) - fraction), mod 256.
; On the half step, SUB 1 at exactly zero wraps to $ff and sets carry.
; INC A then returns to zero preserving carry, so CPL/ADC 1 leaves 1.
; This shares the negative tail and frees room for separate axis writes.
MACRO Plane
Origin\1:
    sub 0
    add a
Frac\1:
    jr c,.negative
    sub 1
    jr nc,.ready
    inc a
.negative
    cpl
    adc 1
.ready
    ld e,a
    IF \1
        ld a,b
        xor 2
        ld d,a
    ELSE
        ld d,b
    ENDC
    ld a,[de]
    cp c
    jr c,Clamp\1
    ld c,a
Write\1:
    ld [hli],a
    IF \1
        ld a,16
    ELSE
        xor a
    ENDC
    ld [hli],a
    inc d
    ld a,[de]
    ld [hli],a
    ld a,[hli]
    add a
    jr nc,Project
    IF !\1
        jr Finish
    ENDC
ENDM

SECTION "WRAM entry",ROMX[$4223],BANK[1]
Entry:
    jp $d62a
EntryEnd:
SECTION "Ray return",ROMX[$4370],BANK[1]
Project:
    ld a,[hl]
    bit 0,a
    jr nz,YPlane
    Plane 0
YPlane:
    Plane 1
Finish:
    cp $fc
    jr nz,.back
    ld a,l
    sub 4
    ld l,a
    ld [hl],255
.back
    xor a
    ld [$cd0f],a
    ld a,115
    ld [$2000],a
    jp $418d
Clamp0:
    ld a,c
    jr Write0
Clamp1:
    ld a,c
    jr Write1
ProjectEnd:
    ASSERT @ == $43d3

; Each axis gets one of two straight-line corrections in the active WRAM
; bank. Integer origins need only a test and a two's complement on negatives.
MACRO Fraction
    ld hl,\1
    and a
    jr nz,.half
    ld a,$30 ; JR NC,.ready
    ld [hli],a
    ld a,8
    ld [hli],a
    ld a,$2f ; CPL
    ld [hli],a
    ld a,$3c ; INC A
    ld [hli],a
    ld a,$18 ; JR .ready
    ld [hli],a
    ld [hl],4
    jp \2
.half
    ld a,$38 ; JR C,.negative
    ld [hli],a
    ld a,5
    ld [hli],a
    ld a,$d6 ; SUB 1
    ld [hli],a
    ld a,1
    ld [hli],a
    ld a,$30 ; JR NC,.ready
    ld [hli],a
    ld [hl],4
    jp \2
ENDM
SECTION "Camera X",ROMX[$4165],BANK[1]
X:
    ld b,l
    jp PatchX
XEnd:
SECTION "Camera Y",ROMX[$418b],BANK[1]
Y:
    ld b,l
    jp PatchY
YEnd:
SECTION "Patch X",ROMX[$41b3],BANK[1]
PatchX:
    Fraction Frac0+$9300,RestoreX
RestoreX:
    ld a,b
    ld [Origin0+$9301],a
    jp $416f
PatchXEnd:
    ASSERT @ <= $4200
SECTION "Patch Y",ROMX[$4244],BANK[1]
PatchY:
    Fraction Frac1+$9300,RestoreY
RestoreY:
    ld a,b
    inc a
    ld [Origin1+$9301],a
    jp $4196
PatchYEnd:
    ASSERT @ <= $4300

; C remains free until the phase table lookup. Pass the column there,
; and retain the exact yaw in L for the displaced bearing calculation.
SECTION "Column selector",ROMX[$40ac],BANK[1]
Column:
    ldh a,[$ffa8]
    ld c,a
    add a
    add a
    or $80
    ld l,a
    ld h,$55
    ld a,[hli]
    ldh [$ffa9],a
    ld a,[hli]
    ldh [$ffaa],a
    ld a,[hli]
    ldh [$ffab],a
    ld l,[hl]
    ld h,$d4
    ld a,[$c197]
    add [hl]
    ldh [$ffae],a
    ld l,a
    ld h,$53
    ld a,[hl]
    ldh [$ffc0],a
Ray:
    jp $d601 ; preserve marker byte at $d600
ColumnEnd:
    ASSERT @ <= $40d4
SECTION "Resident phase address",ROMX[$4322],BANK[1]
Address:
    ld a,[bc]
    ld h,a
    jp $4200
AddressEnd:
    ASSERT @ <= $432a
SECTION "Exact yaw",ROMX[$4205],BANK[1]
Yaw:
    ld a,l
    ld l,e
YawEnd:
