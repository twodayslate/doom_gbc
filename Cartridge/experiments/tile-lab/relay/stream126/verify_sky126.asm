; Test-only entry. Copied to $0150 in a private emulator image.
SECTION "Sky span test", ROMX[$6000], BANK[1]
Harness:
    di
    ld sp,$cf00
    ld a,115
    ld [$2000],a
    xor a
    ld [$c000],a
    ld a,$a5
    ld [$c001],a
.wait
    ld a,[$c000]
    and a
    jr z,.wait
    ld a,$e8
    ldh [$ffa9],a
    ld a,$c0
    ldh [$ffaa],a
.draw
    ldh a,[$ffa1]
    ld b,a
    ldh a,[$ffa0]
    ld e,a
    call $4c90
    ldh a,[$ffa9]
    add 32
    ldh [$ffa9],a
    ldh a,[$ffaa]
    adc 0
    ldh [$ffaa],a
    ldh a,[$ffae]
    add 4
    ldh [$ffae],a
    jr nc,.draw
    xor a
    ld [$c000],a
    jr .wait
HarnessEnd:
