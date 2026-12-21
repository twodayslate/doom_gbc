; The timer maps the source bank with BC pointing at one aligned packet.
; D is its gain page. The next page holds the second sample in each byte.
; Carry selects the first voice, which initializes all 32 accumulator bytes.
        .macro pcm_mix_bank sum_samples
        jp nc,sum_samples
        .rept 16
        ld a,(bc)
        inc c
        ld e,a
        ld a,(de)
        ld (hl+),a
        inc d
        ld a,(de)
        ld (hl+),a
        dec d
        .endm
        jp 0xce86
sum_samples:
        .rept 16
        ld a,(bc)
        inc c
        ld e,a
        ld a,(de)
        add (hl)
        ld (hl+),a
        inc d
        ld a,(de)
        add (hl)
        ld (hl+),a
        dec d
        .endm
        jp 0xce86
        .endm
