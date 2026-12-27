; Bank 242, SM83. Keep move_missile's 59-byte frame, return addresses,
; half-step counter, sector query and impact paths in place.
DEF Advance EQU $66fc
DEF Finish EQU $6706
DEF Scan EQU $5e61

; Combine fractional carry with the signed whole displacement.
MACRO Axis
    ld hl,sp+\1
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hl]
    ld e,a
    add a
    sbc a
    ld d,a
    ld hl,sp+\2
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,\3
    add a
    ld a,[hli]
    adc e
    ld e,a
    ld a,[hl]
    adc d
    ld hl,sp+\4
    ld [hl],e
    inc hl
    ld [hl],a
ENDM

SECTION "Projectile motion", ROMX[$5f9b], BANK[1]
Motion:
    ld hl,sp+56
    ld a,[hld]
    dec hl
    sub [hl]
    jp nc,Finish
    ; XY[slot] = rx, ry, fx, fy. All 16 records fit in one page.
    inc hl
    ld a,[hl]
    add a
    add a
    add $c0
    ld l,a
    ld h,$dc
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    ld a,[hl]
    add c
    ld c,a
    and 127
    ld [hli],a
    ld a,[hl]
    add b
    ld b,a
    and 127
    ld [hl],a
    Axis 10,16,c,26
    Axis 12,18,b,28
    ; Arithmetic right shift rounds down, including for negative slopes.
    ; Only the last half of a multi-step shot receives the odd unit.
    ld hl,sp+14
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hli]
    ld c,a
    ld b,[hl]
    sra b
    rr c
    jr nc,.height
    ld hl,sp+56
    ld a,[hld]
    and a
    jr z,.height
    inc a
    dec hl
    cp [hl]
    jr nz,.height
    inc bc
.height
    ld hl,sp+20
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hli]
    add c
    ld e,a
    ld a,[hl]
    adc b
    ld hl,sp+50
    ld [hl],e
    inc hl
    ld [hl],a
    ld hl,sp+26
    ld a,[hli]
    ld e,a
    ld a,[hli]
    ld d,a
    ld a,[hli]
    ld c,a
    ld b,[hl]
    jp $6085
MotionEnd:
    ASSERT @ <= $6085

; X is tested on every candidate. Keep the left bound in DE between
; candidates. Only the small range with a zero high difference needs
; the low comparison or a second dimension.
SECTION "Ordered body search", ROMX[$5e61], BANK[1]
Near:
    ld c,a
    ld a,[$ddb0]
    add a
    ld b,a
.reload
    ld hl,$ddb2
    ld a,[hli]
    ld e,a
    ld d,[hl]
.loop
    ld a,c
    cp b
    jr nc,.done
    ld l,c
    ld h,$dc
    ld a,[hli]
    ld h,[hl]
    ld l,a
    inc c
    inc c
    ld a,[hli]
    sub e
    ld a,[hld]
    sbc d
    jr nz,.loop
    ld a,[hli]
    sub e
    cp 83
    jr nc,.loop
    inc hl
    ld a,[$ddb4]
    ld e,a
    ld a,[hli]
    sub e
    ld d,a
    ld a,[$ddb5]
    ld e,a
    ld a,[hl]
    sbc e
    jr nz,.reload
    ld a,d
    cp 83
    jr nc,.reload
    ld a,c
    ret
.done
    xor a
    ret
NearEnd:
    ASSERT @ <= $5e9f

; Reject a player coordinate outside the projectile's horizontal radius.
; The original signed 16-bit absolute value leaves -32768 negative.
MACRO PlayerAxis
    ld hl,sp+\1
    ld a,[\2]
    ld e,a
    ld a,[hli]
    sub e
    ld c,a
    ld a,[\2+1]
    ld e,a
    ld a,[hl]
    sbc e
    jr z,.positive\@
    cp $ff
    jr nz,.wide\@
    xor a
    sub c
    jr z,.miss
    ld c,a
.positive\@
    ld a,c
    cp b
    jr nc,.miss
    jr .ok\@
.wide\@
    cp $80
    jr nz,.miss
    ld a,c
    and a
    jr nz,.miss
.ok\@
ENDM

SECTION "Projectile contact", ROMX[$616d], BANK[1]
Contact:
    ; Preserve these two bounds on every accepted half-step, even on
    ; player contact. They are also inputs to the subsequent cursor loop.
    ld hl,sp+26
    ld de,$ddb2
    REPT 2
        ld a,[hli]
        sub 41
        ld [de],a
        inc de
        ld a,[hli]
        sbc 0
        ld [de],a
        inc de
    ENDR
    ld hl,sp+22
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld b,22
    ld a,[hl]
    cp 31
    jr nz,:+
    ld b,27
:
    ld hl,sp+24
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,[hli]
    cp $fe
    jr nz,.player
    ld a,[hl]
    cp $ff
    jr z,.miss
.player
    PlayerAxis 26,$c182
    PlayerAxis 28,$c184
    jr .vertical
.miss
    ; Delay writing the victim locals until a candidate exists.
    ld a,[$ddb0]
    cp 255
    jr z,.fallback
    push bc
    xor a
    call Scan
    pop bc
    and a
    jp z,Advance
    ld c,a
    jr .prepare
.fallback
    ; $ff means the cached body list overflowed. Retain ACTIVE order.
    ld c,0
    jr .prepare
.vertical
    ; Compare signed heights with their high bytes biased by $80.
    ld a,[$c2f9]
    ld l,a
    ld h,0
    REPT 3
        add hl,hl
    ENDR
    ld a,h
    add $c5
    ld h,a
    ld a,[hl]
    sra a
    ld d,a
    ld a,0
    rra
    ld e,a
    ld a,d
    xor $80
    ld d,a
    ; Require z+128 >= floor. SP+57 holds the wrapped sum from Admit.
    ld hl,sp+57
    ld a,[hli]
    ld c,a
    ld a,[hl]
    xor $80
    ld h,a
    ld a,c
    sub e
    ld a,h
    sbc d
    jr c,.miss
    ; Require z <= floor + 56*16. The sector floor fits in signed 8 bits.
    ld a,e
    add $80
    ld e,a
    ld a,d
    adc 3
    ld d,a
    ld hl,sp+30
    ld a,[hli]
    ld c,a
    ld a,[hl]
    xor $80
    ld h,a
    ld a,e
    sub c
    ld a,d
    sbc h
    jr c,.miss
    ; A real cursor is even in 2..192. Use 1 for the player.
    ld c,1
.prepare
    ld hl,sp+22
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,sp+32
    ld [hl],e
    inc hl
    ld [hl],d
    inc hl
    ld a,c
    cp 1
    ld a,$ff
    jr nz,:+
    dec a
:
    ld [hli],a
    ld [hl],$ff
    ld hl,sp+24
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,sp+36
    ld [hl],e
    inc hl
    ld [hl],d
    inc hl
    ld a,b
    sub 16
    ld [hli],a
    xor a
    ld [hl],a
    ld hl,sp+57
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,sp+40
    ld [hl],e
    inc hl
    ld [hl],d
    inc hl
    ld [hl],0
    ld a,c
    cp 2
    jp nc,$63ab
    jp $62ce
ContactEnd:
    ASSERT @ <= $62a8

; Slot states are five bytes into their records. The first six records
; cross from $dd to $de, then the other ten restart at $dd00. B is the
; slot ID, C the count, DE the output cursor. Empty slots cost no call.
MACRO CheckSlot
    IF \1 < 6
        DEF addr EQU $dde5 + 8*\1
    ELSE
        DEF addr EQU $dd05 + 8*(\1-6)
    ENDC
    IF \1 == 0 || \1 == 4 || \1 == 6
        ld hl,addr
    ELSE
        ld l,LOW(addr)
    ENDC
    PURGE addr
    ld a,[hl]
    and a
    call nz,Append
    inc b
ENDM

SECTION "Active projectile list", ROMX[$6802], BANK[1]
List:
    ld hl,sp+0
    ld d,h
    ld e,l
    ld bc,0
    FOR i,9
        CheckSlot i
    ENDR
    jp Tail
ListEnd:
    ASSERT @ <= $6859

; v104 initializes the shot pointers once, jumping over the former
; setup at $5f4d. Preserve the continuation jump at $5f4a.
SECTION "Remaining slot states", ROMX[$5f4d], BANK[1]
Tail:
    FOR i,9,16
        CheckSlot i
    ENDR
    jp $6859
Append:
    dec l
    ld a,[hl]
    cp 41
    ret nc
    ld a,b
    ld [de],a
    inc de
    inc c
    ret
TailEnd:
    ASSERT @ <= $5f9b

; Only the cached-body path reaches this copy, with 0..96 pointers.
; Keep the original grid validation and the full stale-index fallback.
SECTION "Body pointer copy", ROMX[$420c], BANK[1]
Copy:
    add sp,6
    and a
    ret z
    ld b,a
    ld hl,$db40
    ld de,$dc00
.loop
    REPT 2
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    dec b
    jr nz,.loop
    ret
CopyEnd:
    ASSERT @ <= $4221

; C holds the count at entry. B visits the current list, SP+16 counts
; survivors. Only close a hole after an explosion has expired. New effects
; still enter through the existing final live-slot scan at $68fb.
SECTION "Projectile batch", ROMX[$6859], BANK[1]
Batch:
    ld hl,sp+26
    ld a,[hl]
    ld hl,sp+18
    ld [hl],a
.tick
    ld hl,sp+18
    ld a,[hl]
    and a
    jp z,$68fb
    dec [hl]
    ld a,c
    and a
    jp z,$68fb
    ld a,[$c1a4]
    dec a
    jp nz,$68fb
    xor a
    ld b,a
    ld hl,sp+16
    ld [hl],a
.slot
    ld hl,sp+0
    ld e,b
    ld d,0
    add hl,de
    ld a,[hl]
    ld hl,sp+17
    ld [hl],a
    add a
    add a
    add a
    ld h,$dd
    cp 48
    jr nc,.ext
    add $e4
    jr nc,.tag
    inc h
    jr .tag
.ext
    sub 44
.tag
    ld l,a
    ld a,[hli]
    cp 32
    jr nz,.move
    dec [hl]
    jr nz,.keep
    ld hl,$ccf7
    set 7,[hl]
    jr .next
.keep
    ld hl,sp+16
    ld a,[hl]
    inc [hl]
    cp b
    jr z,.next
    ld e,a
    ld d,0
    inc hl
    ld a,[hl]
    ld hl,sp+0
    add hl,de
    ld [hl],a
.next
    inc b
    ld a,b
    cp c
    jr c,.slot
    ld hl,sp+16
    ld c,[hl]
    jr .tick
    ASSERT @ <= $68cd
    ds $68cd-@,$ff
.move
    push bc
    ld e,2
    ld hl,sp+19
    ld a,[hl]
    call $5e9f
    ASSERT @ == $68d6
    pop bc
    ld a,[$c1a4]
    dec a
    jp nz,$694b
    jr .keep
BatchEnd:
    ASSERT @ <= $68fb
