; Cache the exact inputs to the Hangar grille projector. The mask records
; themselves remain in their normal WRAM 6 location until another call
; projects them. No map tiles, lighting, sprites or other WRAM are cached.
DEF Count EQU $a740
DEF Active EQU $ce02
DEF Key EQU $a780
DEF Depth EQU $c1b8
DEF Sector EQU $c500+8*72

; SRAM2 A744..A7EF is reserved for face IDs. The episode has 45 faces
; TOTAL and the Hangar has six. Invalidate on every list rebuild.
SECTION "Invalidate mask projection",ROMX[$4024],BANK[1]
Invalidate:
    xor a
    ld hl,$a7f0
    ld [hl],a
    ld l,LOW(Key)
    ld [hl],a
    ld l,LOW(Count)
    ld [hl],a
    ld [Active],a
InvalidateEnd:
    ASSERT @ == $4032

; Caller has already selected SRAM bank 2. Return convention A=1 skips
; the original projector via its normal stack cleanup at 6074.
SECTION "Check mask projection",ROMX[$5dfb],BANK[1]
Dispatch:
    ld hl,Check
    ld e,109
    call $3ea7
    and a
    jp nz,$6074
    ds $5e0c-@,0
DispatchEnd:
    ASSERT @ == $5e0c

MACRO Field
    ld a,[\1]
    cp [hl]
    jp nz,Miss
    inc l
ENDM
MACRO Save
    ld a,[\1]
    ld [hli],a
ENDM
MACRO Fields
    \1 $c182
    \1 $c183
    \1 $c184
    \1 $c185
    \1 $c197
    \1 $c2d9
    \1 $c0ba
    \1 Sector
    \1 Sector+1
    \1 Count
ENDM

; The six Hangar faces have sector 72 on both sides. Only its floor
; and ceiling affect projection. The visible set can still change at
; a fixed camera, so compare all forty 16-bit opaque distances as well.
SECTION "Stationary masks",ROMX[$4200],BANK[1]
Check:
    ld a,[Count]
    and a
    jp z,Empty
    ld a,[$c196]
    and a
    jp nz,Bypass
    ld a,[$c2ff]
    cp 9
    jp nz,Bypass
    ld hl,Key
    ld a,[hli]
    and a
    jp z,Miss
    Fields Field
    ld de,Depth
    REPT 80
        ld a,[de]
        cp [hl]
        jp nz,Miss
        inc l
        inc de
    ENDR
Hit:
    xor a
    ld [$4000],a
    inc a
    ret
Miss:
    ld hl,Key
    ld a,1
    ld [hli],a
    Fields Save
    ld de,Depth
    REPT 80
        ld a,[de]
        ld [hli],a
        inc de
    ENDR
Reproject:
    xor a
    ld [Active],a
    ret
Empty:
    xor a
    ld [Key],a
    ld [Active],a
    jp Hit
Bypass:
    xor a
    ld [Key],a
    jr Reproject
CheckEnd:
    ASSERT @ <= $5000
    ASSERT Key+11+80 <= $a7f0

; Optional door masks. SRAM1 contains upper clip counts and opaque
; depth IDs in actual ray order. SRAM2 retains only the previous key.
DEF Cutoff EQU $b300
DEF Valid EQU $b328
DEF Distance EQU $b330
DEF Armed EQU $a7db
DEF Raw EQU $a7dc
DEF Shadow EQU $a600
DEF Lanes EQU $dd00
DEF DepthTable EQU $4d00
DEF RowTable EQU $4e00

SECTION "Finish projected masks",ROMX[$605f],BANK[1]
Tail:
    ld hl,After
    ld e,109
    call $3ea7
    ds $606b-@,0
TailEnd:
    ASSERT @ == $606b

SECTION "Consume grille clips",ROMX[$4600],BANK[1]
Before:
    ; Consume validity on every call, including empty and early rear
    ; returns. The next frame may be served by a different renderer.
    ld a,1
    ld [$4000],a
    ld hl,Valid
    ld b,[hl]
    ld [hl],0
    ld a,b
    ld [$b329],a ; Per-draw upper clips for optional hardware sprite masking.
    ld a,2
    ld [$4000],a
    ld a,b
    ld [Armed],a
    jp Check
Clear:
    xor a
    ld [Raw],a
    ld [Active],a
    ret
After:
    ; This is the ordinary projection's cleanup with SRAM 2, WRAM 6.
    ld a,[Active]
    dec a
    jr nz,.none
    ld a,[Key]
    and a
    ret z
    jp Trim
.none
    xor a
    ld [Active],a
    ret

ClipHit:
    ld a,[Key]
    and a
    jr z,.skip
    ld a,[Raw]
    ld b,a
    ld a,[Active]
    or b
    jr z,.skip
    ldh a,[$ff70]
    push af
    ld a,6
    ldh [$ff70],a
    call Trim
    pop af
    ldh [$ff70],a
.skip
    xor a
    ld [$4000],a
    inc a
    ret

; A cached uncut projection remains in place until a moving door
; actually overlaps the camera. Save the original once before trimming.
Trim:
    ld a,[Raw]
    ld b,a
    ld a,[Armed]
    dec a
    jr nz,.restore
    inc a
    ld [Raw],a
    ld [$4000],a
    ld a,b
    and a
    jr nz,.have
    ld hl,Lanes
    ld de,Shadow
    call Copy
.have
    xor a
    ld [Active],a
    jp ApplyClips
.restore
    ld a,b
    and a
    ret z
    xor a
    ld [Raw],a
    inc a
    ld [Active],a
    ld [$4000],a
    ld hl,Shadow
    ld de,Lanes
Copy:
    ld b,30
.loop
    REPT 24
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    dec b
    jr nz,.loop
    ret
; B:C = clip address. HL/DE are aligned lane origins in Shadow/Lanes.
; A zero first layer always has an empty second layer in a projected lane.
Lane:
    ld a,[hli]
    or [hl]
    ret z
    dec hl
    push bc
    push hl
    push de
    call Layer
    pop de
    pop hl
    pop bc
    ld a,l
    add 9
    ld l,a
    ld e,a
    jr nc,:+
    inc h
    inc d
:
    ld a,[hli]
    or [hl]
    ret z
    dec hl
    push de
    call Layer
    pop de
    ; Promote a surviving second layer if its partner became empty.
    ld a,e
    sub 9
    ld l,a
    ld a,d
    sbc 0
    ld h,a
    ld a,[hli]
    or [hl]
    ret nz
    dec hl
    ld a,[de]
    ld c,a
    inc de
    ld a,[de]
    dec de
    or c
    ret z
    REPT 9
        ld a,[de]
        ld [hli],a
        xor a
        ld [de],a
        inc de
    ENDR
    ret

Layer:
    ld a,[bc]
    and a
    jr z,.show
    ; Compare the unrounded grille depth against this lane's door.
    ; Foreground rails must stay visible over more distant door leaves.
    push af
    push hl
    ld a,c
    add LOW(Distance)
    ld c,a
    ld a,[bc]
    add a
    ld c,a
    ld b,HIGH(DepthTable)
    ld a,[bc]
    sub [hl]
    inc hl
    inc c
    ld a,[bc]
    sbc [hl]
    pop hl
    jr nc,.foreground
    pop af
    cp 28
    jr nc,.hidden
    add a
    add a
    add a
    ld c,a
    ld b,HIGH(RowTable)
    REPT 2
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    REPT 7
        ld a,[bc]
        and [hl]
        ld [de],a
        inc hl
        inc de
        inc c
    ENDR
    ld h,d
    ld l,e
    dec hl
    xor a
    REPT 7
        or [hl]
        dec hl
    ENDR
    jr nz,.visible
    ld [hld],a
    ld [hl],a
    ret
.foreground
    pop af
.show
    REPT 9
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
.visible
    ld a,1
    ld [Active],a
    ret
.hidden
    xor a
    REPT 9
        ld [de],a
        inc de
    ENDR
    ret
ApplyClips:
    FOR lane,40
        ld bc,Cutoff+lane
        ld hl,Shadow+18*lane
        ld de,Lanes+18*lane
        call Lane
    ENDR
    ret
BeforeEnd:
    ASSERT @ <= DepthTable
    ASSERT Shadow+40*18 == $a8d0
