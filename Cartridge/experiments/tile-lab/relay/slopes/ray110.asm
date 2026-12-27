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

; Use HL as a streaming destination for all four fields. DE selects
; the depth and tangent pages. C retains the previous depth for clipping.
; Only the output pointer advances on each load or store.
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
    ld e,a
    IF \1
        ld d,b
        inc d
        inc d
    ELSE
        ld d,b
    ENDC
    ld a,[de]
    cp c
    jr c,Clamp\1
    ld c,a
Save\1:
    ld [hli],a
    IF \1
        ld a,16
    ELSE
        xor a
        jr Axis
    ENDC
ENDM

SECTION "Kernel image", ROMX[$4300], BANK[1]
Image:
; Only the address is linked. The active display buffer selects WRAM at runtime.
LOAD "Grid kernel", WRAMX[$d600], BANK[1]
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
    ; Store the candidate sector first. A shutter replaces it with 253.
    ; Peel the first crossing. Every fan includes at least one record,
    ; so the first terminal can exit without entering the general loop.
    ld de,$d700
    ld a,[hli]
    ld [de],a
    ld e,3
    ld a,[hli]
    cp 126
    jr nc,.last
    ld [de],a
    ld c,a
    ld a,[bc]
    rra
    jr c,.shutter
.open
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
    ld [de],a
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
    ld hl,$d700
    ld c,l
Project:
    ld a,[hl]
    bit 0,a
    jr nz,YPlane
    Plane 0
YPlane:
    Plane 1
Axis:
    ld [hli],a
    inc d
    ld a,[de]
    ld [hli],a
    ld a,[hli]
    add a
    jr nc,Project
    cp $fc
    jr nz,.back
    ; The sentinel overrides depth and retains both axis and tangent.
    ld a,l
    sub 4
    ld l,a
    ld [hl],255
.back
    xor a
    ld [$cd0f],a
    ld a,115
    ld [$2000],a
    ; Bank 115 enters with JP on both paths. BC was the only push.
    jp $414e
; A non-monotone depth reuses C, leaving C unchanged.
Clamp0:
    ld a,c
    jr Save0
Clamp1:
    ld a,c
    jr Save1
KernelEnd:
ENDL
    ASSERT KernelEnd <= $d6d4
