; V90 diagnostic only. Three banks, matching the paired cache layout.
; Install the same page-owned neutral light as the normal source build.
SECTION "Live page", ROMX[$716c], BANK[1]  ; 234
Live:
    ld a,[$c2ff]
    cp 9
    jr nz,.other
    ld a,c
    ld [$d218],a
    jp $7196
.other
    ld hl,$c2fb
    ld a,c
    cp [hl]
    jr z,$7196
    ld [hl],a
    ld de,$6a20
    ds $7185-@,0

SECTION "Publish ramp", ROMX[$41ea], BANK[1]
    ld hl,$72bd  ; shared_light, all 3 ramps in the same page
    ld a,[$c2fb]
    add a
    add a
    add a
    add l
    ld l,a
    push hl
    ld hl,$0105
    push hl
    call $0eac
    add sp,4
    ret
    ASSERT @ <= $4200

SECTION "First presenter", ROMX[$7746], BANK[2] ; 244
    call PageLight
SECTION "Second presenter", ROMX[$77cd], BANK[2]
    call PageLight
SECTION "Present page", ROMX[$7fcf], BANK[2]
PageLight:
    ld a,[$c2ff]
    cp 9
    jr nz,.finish
    ld hl,sp+4
    ldh a,[$ff70]
    ld b,a
    ld a,[hl]
    ldh [$ff70],a
    ld a,[$d218]
    ld c,a
    ld a,b
    ldh [$ff70],a
    ld hl,$c2fb
    ld a,c
    cp [hl]
    jr z,.finish
    ld [hl],a
    ld e,234
    ld hl,$41ea
    call $3ea7
.finish
    jp $75f4
    ASSERT @ <= $8000

SECTION "Decode tagged map pointer", ROMX[$4448], BANK[3] ; 249
    jp Tagged
SECTION "Cached page", ROMX[$5051], BANK[3]
    ret  ; Already staged. Do not rewrite the visible palette here.
Tagged:
    ld a,[hl]
    rlca
    rlca
    and 3
    ld [$d218],a
    ld a,[hl]
    and $3f
    or $40
    ld b,a
    push bc
    jp $503b
    ASSERT @ <= $5078
