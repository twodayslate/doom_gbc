; Keep a live entry at D780 in each WRAM bank. The active case now
; installs a branch to the prelinked routine in bank 115. The inactive
; case forwards to the original projection without the clipping pass.
SECTION "Select resident code",ROMX[$45a8],BANK[1]
Install:
    ld hl,$d780
    ld a,$c3
    ld [hli],a
    ld a,$d4
    ld [hli],a
    ld [hl],$4f
    jp $44ec
Plain:
    ld hl,$d780
    ; LD H,$d9 / LD A,[HL] / JP $4573
    ld a,$26
    ld [hli],a
    ld a,$d9
    ld [hli],a
    ld a,$7e
    ld [hli],a
    ld a,$c3
    ld [hli],a
    ld a,$73
    ld [hli],a
    ld a,$45
    ld [hli],a
    jp $4400
InstallEnd:
    ASSERT @ <= $4600

; The 37 x 23 page directory ends at $4ea6. On a cold draw copy the
; resident projector to D600 in three groups and one final byte.
SECTION "Load projector",ROMX[$4ec0],BANK[1]
Transfer:
    REPT 70
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    dec b
    jp nz,Transfer
    ld a,[hli]
    ld [de],a
    inc e
    jp $4061
TransferEnd:
    ASSERT @ <= $5000
