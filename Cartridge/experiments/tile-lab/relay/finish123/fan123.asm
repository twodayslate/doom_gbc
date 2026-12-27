; SRAM 1. The 64 post tags, pin and travel counters end at $a345.
; FanBank is zero until all 128 pointers at $ae00 and the group are ready.
DEF FanBank EQU $a346
DEF FanSlot EQU $a347
DEF FanGroup EQU $a348
DEF Group EQU $d61e

SECTION "Release before live ray writes", ROMX[$407f], BANK[1]
Live:
    ; Live bearing records at $a400..$b3ff can overwrite the pointer page.
    ld a,1
    ld [$4000],a
    xor a
    ld [FanBank],a
    ld [$4000],a
    ld e,232
    ld hl,$7e9c
    jp $3ea7
LiveEnd:
    ASSERT @ <= $4100

SECTION "Fan entry", ROMX[$4100], BANK[1]
Entry:
    jp Lookup
EntryEnd:

SECTION "Reuse decoded bearings", ROMX[$7c00], BANK[1]
Lookup:
    ; The cell directory has already rejected bank zero. BC is an exact
    ; bank/slot key, independent of yaw, actor state or moving sectors.
    ; DE is the origin used by the following live camera adjustment.
    ld a,1
    ld [$4000],a
    ld hl,FanBank
    ld a,[hli]
    cp b
    jr nz,Miss
    ld a,[hli]
    cp c
    jr nz,Miss
Hit:
    ; Group lives in the alternating WRAM draw buffer. Restore it even
    ; if this draw is the second pass over the same origin.
    ld a,[hl]
    ld [Group],a
Finish:
    xor a
    ld [$4000],a
    jp $4114
Miss:
    xor a
    ld [FanBank],a
    ld [$4000],a
    push de
    push bc
    ld a,c
    ld [Group],a
    ld e,b
    ld hl,$4000
    call $3ea7
    pop bc
    pop de
    ld a,1
    ld [$4000],a
    ld a,[Group]
    ld hl,FanGroup
    ld [hld],a
    ld [hl],c
    dec l
    ld [hl],b
    jr Finish
LookupEnd:
    ASSERT @ <= $7d00
