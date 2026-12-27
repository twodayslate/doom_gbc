; Keep the grid dispatcher and camera ABI. Preserve the two bytes
; used to detect the resident kernel, the ReadCell ABI and the PCM flag.
SECTION "Select", ROMX[$4200], BANK[1]
Select:
    ld h,$6b
    ld b,[hl]
    inc h
    ld c,[hl]
    push bc
    jp Prepare

MACRO SwitchLow
    ld [$cd0f],a
    ld [$2000],a
ENDM

; C is the last projected depth. Walk forward through the output
; instead of writing the axis first and backing up to the depth.
MACRO Plane
Origin\1:
    sub 0
    add a
    jr c,Frac\1.negative
Frac\1:
    sub 0
    jr nc,Neg\1.ready
    ld a,1
    jr Neg\1.ready
.negative
    ; CPL leaves carry set. ADC adds both the camera fraction and
    ; the one needed to form the two's complement, modulo 256.
    cpl
Neg\1:
    adc 0
.ready
    ld l,a
    IF \1
        ld h,b
        inc h
        inc h
    ELSE
        ld h,b
    ENDC
    ld a,[hl]
    cp c
    jr nc,.ordered
    ld a,c
.ordered
    ld c,a
    ld [de],a
    inc e
    IF \1
        ld a,16
    ELSE
        xor a
        jr Axis
    ENDC
ENDM

SECTION "Kernel image", ROMX[$4300], BANK[1]
Image:
LOAD "Grid kernel", WRAMX[$d600], BANK[2]
Kernel:
    ld a,l
    ld a,20
    ld [$cd0f],a
    ld [$2000],a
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
; The camera writes four immediate operands in WRAM once per redraw.
; Phase selects a path. The unquantized angle in BC still supplies the
; depth and tangent tables after the path is copied.
Prepare:
Phase:
    ld h,0
Base:
    ld a,0
    or [hl]
    ld l,a
Page:
    ld h,0
    xor a
    ld [$4000],a
BankNo:
    ld a,0
Fetch:
    SwitchLow
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld b,$b4
    ; Peel the first crossing. Every fan includes at least one record,
    ; so the first terminal can exit without entering the general loop.
    ld de,$d700
    ld a,[hli]
    ld [de],a
    ld e,3
    ld a,[hli]
    cp 126
    jr nc,.last
    ld c,a
    ld a,[bc]
    rra
    jr c,.shutter
.open
    ld a,c
    ld [de],a
    inc e
    ld a,[hli]
    ld [de],a
    inc e
    inc e
    inc e
    ld a,[hli]
.sector
    cp 126
    jr nc,.last
    ld c,a
    ld a,[bc]
    rra
    jr nc,.open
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
    xor 3 ; E points at byte 3 of each four-byte record
    ldh [$ff9c],a
    pop bc
    ld a,c
    SwitchLow
    ld e,0
    ld c,e
Project:
    ld a,[de]
    bit 0,a
    jr nz,YPlane
    Plane 0
YPlane:
    Plane 1
Axis:
    ld [de],a
    inc e
    inc h
    ld a,[hl]
    ld [de],a
    inc e
    ld a,[de]
    inc e
    IF DEF(FAST_TAG)
        ; Ordinary sectors are below 126. Doubling a terminal tag sets
        ; carry and maps only the range sentinel ($fe) to $fc.
        add a
        jr nc,Project
        cp $fc
    ELSE
        cp 253
        jr c,Project
        cp 254
    ENDC
    jr nz,.back
    ld a,e
    sub 4
    ld e,a
    ld a,255
    ld [de],a
.back
    xor a
    ld [$cd0f],a
    ld a,115
    ld [$2000],a
    ; Bank 115 enters with JP on both paths. BC was the only push.
    jp $414e
KernelEnd:
ENDL
    ASSERT KernelEnd <= $d6d4
