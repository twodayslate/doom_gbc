        .include "global.s"
        .globl _music_play_isr, _SIO_update
        .area _HEADER_TIMER (ABS)
        .org 0x50
        jp .timer_ISR

        .area _HOME
.timer_ISR::
        push af
        ldh a,(0xff)
        and #0xfe
        cp #4
        ; The native scene owns TIM, optionally with geometry VBlank. GB Studio retains its boot handler.
        jp z,_pcm_kernel
        ei
        push hl
        push bc
        push de
        call _music_play_isr
        call _SIO_update
        pop de
        pop bc
        pop hl
        WAIT_STAT
        pop af
        reti

; The naked renderer kernels temporarily map banks outside GBDK's call ABI.
; Publish the bank before the hardware write, including when restoring it.
_pcm_map_render_bank::
        ld (#0xcd0f),a
        ld (#0x2000),a
        ret
_pcm_restore_render_bank::
        push af
        xor a
        ld (#0xcd0f),a
        pop af
        ld (#0x2000),a
        ret

_pcm_kernel::
        ; The vector has saved AF. The kernel runs in fixed ROM so it can
        ; read two ROM banks without switching WRAM or SRAM.
        push bc
        ; Latch physical button edges even when one renderer pass spans several
        ; LCD refreshes. Restore P1 selection if joypad() was interrupted.
        ldh a,(0x00)
        ld b,a
        ld a,#0x10
        ldh (0x00),a
        ldh a,(0x00)
        ldh a,(0x00)
        cpl
        and #15
        ld c,a
        ld a,b
        ldh (0x00),a
        push hl
        ld hl,#0xcd69
        ld a,(hl)
        cpl
        and c
        ld (hl),c
        jr z,47009$
        ld hl,#0xcd1a
        or (hl)
        ld (hl),a
        ld hl,#0xcd6a
        or (hl)
        ld (hl),a
47009$:
        ; 341 1/3 interrupts per second, 105/1024 of a Doom tic each.
        ld hl,#0xcd6b
        ld a,(hl)
        add #105
        ld (hl+),a
        jp nc,47011$
        inc (hl)
        bit 2,(hl)
        jp z,47011$
        ld (hl),#0
        inc hl
        inc (hl)
        ; Capture the complete D-pad/button level for this35Hz tic.
        ; A short button tap is credited to its next sampled command.
        ld a,#0x20
        ldh (0x00),a
        ldh a,(0x00)
        ldh a,(0x00)
        cpl
        and #15
        ld l,a
        ld a,b
        ldh (0x00),a
        ld a,(#0xcd1a)
        or c
        swap a
        or l
        ld c,a
        ld a,(#0xcd17)
        or a
        jp z,47011$
        push de
        ; Compare the full16-bit distance before touching persistent cells.
        ld a,(#0xcd12)
        ld e,a
        ld a,(#0xcd10)
        sub e
        ld a,(#0xcd13)
        ld d,a
        ld a,(#0xcd11)
        sbc d
        cp #2
        jr nc,47123$
        ld a,(#0xcd10)
        ld l,a
        ld a,(#0xcd11)
        and #1
        add #0xde
        ld h,a
        ldh a,(#0x70)
        ld e,a
        ld a,#5
        ldh (#0x70),a
        ld (hl),c
        ld a,e
        ldh (#0x70),a
        ld hl,#0xcd10
        inc (hl)
        jr nz,47124$
        inc hl
        inc (hl)
47124$:
        xor a
        ld (#0xcd1a),a
        pop de
        jr 47011$
47123$:
        ; Never replay overwritten input. Preserve the unread queue and
        ; report a capacity fault if a producer outruns512 pending tics.
        ld a,#1
        ld (#0xcd18),a
        xor a
        ld (#0xcd17),a
        pop de
47011$:
        pop hl
        ld a,(#0xce58)
        or a
        jp nz,47114$
        ld a,(#0xcd00)
        ld b,a
        ld a,(#0xcd08)
        or b
        jr nz,47010$
        ; The last audio packet has finished. Only the trigger sampler runs.
        xor a
        ldh (#0x1a),a
        pop bc
        pop af
        reti
47010$:
        push de
        push hl
        ld a,#1
        ld (#0x3000),a
        ld hl,#0xcd00
        ld de,#0xcd40
        call 47004$
        push af
        ld hl,#0xcd08
        ld de,#0xcd50
        call 47004$
        ld c,a
        pop af
        ld b,a
        ld hl,#0xcd50
        ld a,b
        or a
        jp z,47600$
        ld hl,#0xcd40
        ld a,c
        or a
        jp z,47600$
        ; Both common and extended voices share the exact fully unrolled mean.
        ld de,#0xcd50
        jp 47132$
47004$:
        ld a,(hl)
        or a
        ret z
        ld (#0x2000),a
        inc hl
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        ld a,(hl)
        sub #1
        ld (hl+),a
        ld a,(hl)
        sbc #0
        ld (hl-),a
        or (hl)
        dec hl
        dec hl
        dec hl
        jr nz,47005$
        ld (hl),#0
47005$:
        inc hl
        ld a,c
        add #16
        ld (hl+),a
        ld a,b
        adc #0
        ld (hl),a
        ld h,b
        ld l,c
        ; A packet is always sixteen bytes and cannot cross a page.
        .rept 16
        ld a,(hl+)
        ld (de),a
        inc e
        .endm
        ld a,#193
        ld (#0x2000),a
        ld a,#1
        ret
47114$:
        ld a,#1
        ld (#0x3000),a
        ld a,#193
        ld (#0x2000),a
        jp 47100$
47115$:
        xor a
        ld (#0x3000),a
        ld a,(#0xcd0f)
        or a
        jr nz,47000$
        ldh a,(#__current_bank)
47000$:
        ld (#0x2000),a
        ret
47117$:
        call 47115$
47003$:
        pop hl
        pop de
        pop bc
        pop af
        reti
        .area _CODE_449
; Each aligned page translates both packed nibbles at once. A second set
; of pages clamps an accumulated sample for the number of active voices.
.include "pcm_gain.i"
47100$:
        push de
        push hl
        ; The common one/two-voice case applies each gain to a packed
        ; byte. Only three or more sources need the 32-sample accumulator.
        ld d,#0
        .macro count_pcm_voice addr,slot,second,done
        ld a,(#addr)
        or a
        jr z,done
        inc d
        ld a,d
        cp #3
        jp z,47128$
        ld a,#slot
        bit 1,d
        jr nz,second
        ld (#0xce5b),a
        jr done
second:
        ld (#0xce5c),a
done:
        .endm
        count_pcm_voice 0xcd00,0,47210$,47200$
        count_pcm_voice 0xcd08,1,47211$,47201$
        count_pcm_voice 0xce10,2,47212$,47202$
        count_pcm_voice 0xce18,3,47213$,47203$
        count_pcm_voice 0xce20,4,47214$,47204$
        count_pcm_voice 0xce28,5,47215$,47205$
        count_pcm_voice 0xce30,6,47216$,47206$
        count_pcm_voice 0xce38,7,47217$,47207$
47127$:
        ld a,d
        ld (#0xce5a),a
        or a
        jp z,47130$
        ld a,(#0xce5b)
        ld de,#0xcd40
        call 47131$
        ld hl,#0xcd40
        ld a,(#0xce5a)
        dec a
        jp z,47600$
        ld a,(#0xce5c)
        ld de,#0xcd50
        call 47131$
        ld hl,#0xcd40
        ld de,#0xcd50
47132$:
        .rept 16
        ld a,(de)
        ld b,a
        xor (hl)
        and #0xee
        rrca
        ld c,a
        ld a,b
        and (hl)
        add c
        ld (hl+),a
        inc e
        .endm
        ld hl,#0xcd40
        jp 47600$
47131$:
        ; CE5E is IRQ-private PCM scratch; keep the selector off the stack.
        ld (#0xce5e),a
        ld h,#0xcd
        cp #2
        jr c,47133$
        inc h
47133$:
        add a
        add a
        add a
        ld l,a
        call 47004$
        ld b,d
        ld a,e
        sub #16
        ld c,a
        ld a,(#0xce5e)
        add #0x50
        ld l,a
        ld h,#0xce
        ld a,(hl)
        cp #8
        ret z
        add #0x3f
        ld h,a
        .rept 16
        ld a,(bc)
        ld l,a
        ld a,(hl)
        ld (bc),a
        inc c
        .endm
        ret
47128$:
        ; CE80..CE8B holds the bank-switch trampoline. Code in fixed WRAM
        ; remains accessible while the cartridge maps each sample bank.
        ld a,(#0xce5d)
        or a
        jr nz,47502$
        ld hl,#47503$
        ld de,#0xce80
        ld b,#(47504$-47503$)
47505$:
        ld a,(hl+)
        ld (de),a
        inc e
        dec b
        jr nz,47505$
        ld a,#1
        ld (#0xce5d),a
47502$:
        xor a
        ld (#0xce5a),a
        .macro mix_pcm_voice addr,gain,done
        ld hl,#addr
        ld a,(hl)
        or a
        jr z,done
        ld a,(#gain)
        call 47310$
done:
        .endm
        mix_pcm_voice 0xcd00,0xce50,47300$
        mix_pcm_voice 0xcd08,0xce51,47301$
        mix_pcm_voice 0xce10,0xce52,47302$
        mix_pcm_voice 0xce18,0xce53,47303$
        mix_pcm_voice 0xce20,0xce54,47304$
        mix_pcm_voice 0xce28,0xce55,47305$
        mix_pcm_voice 0xce30,0xce56,47306$
        mix_pcm_voice 0xce38,0xce57,47307$
        ld a,(#0xce5a)
        jp 47107$
47310$:
        ; A holds the gain and HL addresses the packed sample cursor.
        dec a
        add a
        add #0x6c
        ld d,a
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld c,a
        ld a,(hl-)
        ld b,a
        ld a,c
        add #16
        ld (hl+),a
        ld a,b
        adc #0
        ld (hl+),a
        ld a,(hl)
        sub #1
        ld (hl+),a
        ld a,(hl)
        sbc #0
        ld (hl-),a
        or (hl)
        jr nz,47501$
        dec hl
        dec hl
        dec hl
        ld (hl),#0
47501$:
        ld hl,#0xce5a
        inc (hl)
        ld a,(hl)
        cp #2
        ld a,e
        ld hl,#0xce60
        jp 0xce80
47130$:
        ld (#0xce58),a
        ldh (#0x1a),a
        jp 47117$
47107$:
        add #0x47
        ld d,a
        ld hl,#0xce60
        .irp dest,0xcd40,0xcd41,0xcd42,0xcd43,0xcd44,0xcd45,0xcd46,0xcd47,0xcd48,0xcd49,0xcd4a,0xcd4b,0xcd4c,0xcd4d,0xcd4e,0xcd4f
        ld a,(hl+)
        ld e,a
        ld a,(de)
        swap a
        ld c,a
        ld a,(hl+)
        ld e,a
        ld a,(de)
        or c
        ld (#dest),a
        .endm
        ld hl,#0xcd40
        jp 47600$

47600$:
        ; Keep the music routed and minimize CH3 DAC downtime. Unrolling
        ; the sixteen writes avoids a sustained buzz at the packet rate.
        xor a
        ldh (#0x1a),a
        ld a,(hl+)
        ldh (#0x30),a
        ld a,(hl+)
        ldh (#0x31),a
        ld a,(hl+)
        ldh (#0x32),a
        ld a,(hl+)
        ldh (#0x33),a
        ld a,(hl+)
        ldh (#0x34),a
        ld a,(hl+)
        ldh (#0x35),a
        ld a,(hl+)
        ldh (#0x36),a
        ld a,(hl+)
        ldh (#0x37),a
        ld a,(hl+)
        ldh (#0x38),a
        ld a,(hl+)
        ldh (#0x39),a
        ld a,(hl+)
        ldh (#0x3a),a
        ld a,(hl+)
        ldh (#0x3b),a
        ld a,(hl+)
        ldh (#0x3c),a
        ld a,(hl+)
        ldh (#0x3d),a
        ld a,(hl+)
        ldh (#0x3e),a
        ld a,(hl+)
        ldh (#0x3f),a
        ld a,#0x80
        ldh (#0x1a),a
        ld a,#0x87
        ldh (#0x1e),a
        jp 47117$

47503$:
        ld (#0x2000),a
        jp 0x7c00               ; Identical kernel offset in every sound bank.
        ld a,#193
        ld (#0x2000),a
        ret
47504$:
