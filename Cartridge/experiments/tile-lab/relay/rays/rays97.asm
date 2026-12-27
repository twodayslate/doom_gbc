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
        ld a,b
        add 2
        ld h,a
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
    jp SelectBank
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
SelectBank:
    ld [$2000],a
    jp Select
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
    ld de,$d700
    ld b,$b4
    jr .copy
.open
    ld a,c
    ld [de],a
    inc e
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
    and $fc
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
    cp 253
    inc e
    jr c,Project
.finished
    cp 254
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

; The 4-byte stream remains in the old format so stationary cache
; entries still work at different screen positions. Read the sector
; before advancing the cursor. A terminal never needs the next record.
SECTION "Crossings", ROMX[$419f], BANK[2]
Distance:
    ldh a,[$ffa5]
    ld l,a
    ld h,$d7
    ld e,[hl]
    inc l
    inc l
    inc l
    ld a,[hl]
    ldh [$ffaf],a
    ld c,a
    cp $fd
    jr nc,.terminal
    ld a,l
    inc a
    ldh [$ffa5],a
    ldh a,[$ffab]
    ld h,a
    ld l,e
    ld a,[hl]
    ldh [$ffa3],a
    ldh a,[$ffa4]
    ld e,a
    ld l,a
    ld h,$d9
    ld b,[hl]
    ld l,c
    ld a,[hl]
    ; Leave HL at the near ceiling on a change. With a shared
    ; ceiling, DEC H gives the corresponding near floor.
    ld l,e
    cp b
    jr nz,$41ec
    dec h
    ld b,[hl]
    ld l,c
    ld a,[hl]
    sub b
    jp nz,$4214
    ld a,l
    ldh [$ffa4],a
    jr Distance
.terminal
    dec l
    ld a,[hld]
    ldh [$ffa7],a
    ld a,[hl]
    ldh [$ffa6],a
    ldh a,[$ffab]
    ld h,a
    ld l,e
    ld a,[hl]
    ldh [$ffa3],a
    ld a,c
    jp $426f
DistanceEnd:
    ASSERT @ <= $41ec

; A100 holds 256 generation tags, A200 holds the door index. The
; 4 KiB pool has 128 32-byte slots, so opposite bearings alias. Clear
; the opposite tag before reusing a slot. Invalidate_rays reserves 0.
MACRO Slot
    ld a,l
    swap a
    rlca
    ld h,a
    and $e0
    ld l,a
    ld a,h
    and 15
    add $a4
    ld h,a
    ld de,$d700
ENDM

SECTION "Turn cache",ROMX[$40da],BANK[2]
Lookup:
    ld a,1
    ld [$4000],a
    ld h,$a1
    ld a,[$d555]
    cp [hl]
    jr nz,.miss
    inc h
    ld a,[hl]
    ldh [$ff9d],a
    Slot
.copy
    REPT 4
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    cp 253
    jr c,.copy
    jp $418d
.miss
    ld b,l
    ld a,l
    xor $80
    ld l,a
    ld [hl],0
    ld l,b
    ; Fall through to the miss entry, JP Kernel in the combined build.
    ds $4117-@,0
LookupEnd:
    ASSERT @ == $4117

SECTION "Save turn",ROMX[$414e],BANK[2]
Save:
    ld a,[$d554]
    or a
    jr z,$418d
    ldh a,[$ff9c]
    cp 32
    jr nc,$418d
    ld a,1
    ld [$4000],a
    ldh a,[$ffae]
    ld l,a
    ld h,$a1
    ld a,[$d555]
    ld [hl],a
    inc h
    ldh a,[$ff9d]
    ld [hl],a
    Slot
.copy
    REPT 4
        ld a,[de]
        ld [hli],a
        inc e
    ENDR
    cp 253
    jr c,.copy
    ds $418d-@,0
SaveEnd:
    ASSERT @ == $418d

; Look up the side bits directly in the raster bank. Neither a cache
; hit nor the fan reader needs to touch SRAM 2 for this column.
SECTION "Bearing",ROMX[$40ac],BANK[2]
Bearing:
    ; Four adjacent bytes per column let HLI stream the two canvas
    ; bytes, correction page and signed bearing offset in order.
    ldh a,[$ffa8]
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
    ld a,[$c197]
    add [hl]
    ldh [$ffae],a
    ld l,a
    ld h,$53
    ld a,[hl]
    ldh [$ffc0],a
    ld a,[$d554]
    and a
    jp z,Kernel
    jr $40da
BearingEnd:
    ASSERT @ <= $40da
