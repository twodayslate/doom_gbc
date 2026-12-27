; Bank 238. v98 ViewShot ends with JP $58ac at $5889. Its two exits
; skip this entire region. Keep $58ac and both projectile exits intact.
DEF defer EQU $7790
DEF send EQU $779b

SECTION "Past the transfer window", ROMX[$588c], BANK[1]
Late:
    ; Uncached modes also use this branch with the redraw byte in A.
    ; Preserve the immediate redraw and the zero-flag deferral.
    or a
    jp z,defer
    cp 148                  ; even a zero-tile transfer is now too late
    jp c,send
    jp $7786                ; apply the same weapon guard as an early page
LateEnd:
Recovery:
    ; G.delay is 1 or 2. Only the pistol and shotgun offer a safe
    ; recovery interval. Both start each new attack at pose zero.
    ld a,[$c198]
    dec a
    cp 2
    jp nc,send
    ld a,[$c1a0]
    or a
    jp z,send
    jp defer
RecoveryEnd:
    ASSERT @ <= $58ac

SECTION "Rollover", ROMX[$7776], BANK[1]
Rollover:
    jp Late

SECTION "Inspect short delays", ROMX[$778c], BANK[1]
Guard:
    jp c,Recovery
    nop
    ASSERT @ == defer

; Bank 247. Both sight tests and the chase use only stack arguments.
; The caller set E to the target bank. A pending upload can clobber E
; and HL, so restore both immediately before the original banked call.
; v109's stride table ends at $5a25, followed by slack up to $5a4a.
SECTION "Expensive actor operations", ROMX[$5a25], BANK[1]
Sight:
    call Due
    ld e,$ee
    ld hl,$4b97
    ret
Chase:
    call Due
    ld e,$fa
    ld hl,$5637
    ret
Due:
    ld a,[$c28a]
    and a
    ret z
    ldh a,[$ff44]
ActorLine:
    cp 104
    ret c
    cp 144
    ret nc
    jp $15ee
DueEnd:
    ASSERT @ <= $5a4a

SECTION "Look", ROMX[$5504], BANK[1]
    call Sight
SECTION "Attack", ROMX[$5649], BANK[1]
    call Sight
SECTION "Pursuit", ROMX[$572e], BANK[1]
    call Chase
