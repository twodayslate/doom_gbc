; Image still starts D600, with its two kernel marker bytes and D60C
; ReadCell entry. Stop in WRAM long enough to use three patched operands.
SECTION "Resident jump", ROMX[$4309], BANK[1]
Bridge:
    jr $431b
BridgeEnd:

SECTION "Resident selectors", ROMX[$431b], BANK[1]
Address:
    ld h,0 ; D61C, camera displacement page from existing camera code
    ld d,0 ; D61E, high bank group from existing fan decoder
    ld e,[hl]
    ld b,0 ; D621, phase page set by the pass prologue
    ldh a,[$ffa8]
    ld c,a
    ld a,[bc]
    ld h,a
    jp $4200
AddressEnd:
    ASSERT @ <= $432c

SECTION "Projected fan", ROMX[$4200], BANK[1]
Select:
    ld b,[hl]
    inc h
    ld c,[hl]
    push bc
    inc h
    ld l,e
    ldh a,[$ffae]
    add [hl]
    ld l,a
    ld h,$ae
    ld a,1
    ld [$4000],a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    xor a
    ld [$4000],a
    ld a,h
    rlca
    rlca
    rlca
    and 7
    or d
    add hl,hl
    res 7,h
    set 6,h
    jp $d62c
SelectEnd:
    ASSERT @ <= $4243

; The high byte of the destination of the phase jump selects the lookup
; row. Install the corresponding 20 yaw offsets using LD [HL+],A.
SECTION "Left", ROMX[$4404], BANK[1]
Left:
    ld hl,$7d14
LeftEnd:
SECTION "Pass", ROMX[$4407], BANK[1]
Pass:
    ld a,h
    ld [$d621],a
    jp hl
PassEnd:
    ASSERT @ <= $4413
SECTION "Right", ROMX[$445a], BANK[1]
Right:
    pop hl
    ld hl,$7e14
    jp $4407
RightEnd:
SECTION "Door", ROMX[$454d], BANK[1]
Door:
    ld hl,$7f14
    jp $4407
DoorEnd:
