; Native bank 247. The original banked function takes elapsed on the stack,
; keeps 15 local bytes and leaves through ADD SP,15. The full iteration loop
; still owns stale indices, one actor and unscheduled views.
DEF DispatchLoop EQU $5a60
DEF RestorePage EQU $5a4a
DEF ReturnAI EQU $5b99
DEF Allocate EQU $4208
DEF Think EQU $528d
SECTION "Indexed actors",ROMX[$58aa],BANK[1]
Schedule:
    add sp,-15
    ld hl,sp+21
    ld a,[hl]
    and a
    jp z,ReturnAI
    ld hl,sp+0
    ld [hl],0
    ld a,4
    ldh [$ff70],a
    ld a,[$d8f8]
    cp 121
    jp nc,.active
    ld b,a
    ld hl,$c271
    ld a,[$d8fa]
    cp [hl]
    jp nz,.active
    inc hl
    ld a,[$d8fb]
    cp [hl]
    jp nz,.active
    ld a,b
    and a
    jp z,ReturnAI
    cp 2
    jp c,.indexed
    ld a,[$c2ff]
    cp 5
    jr nc,.cached
    ld a,b
    cp 5
    jp c,.indexed
    ; Preserve the queue check for detailed views with at least five actors.
    push bc
    ld e,$f2
    ld hl,$7f76
    call $3ea7
    ld a,b
    and a
    ld a,c
    pop bc
    jr nz,.crowd
    cp 8
    jp c,.indexed
.cached
    ld a,b
    cp 5
    jr c,.cursor
.crowd
    ld a,[$c18a]
    and 3
    jp z,ReturnAI
.cursor
    ; B = count. The highest ID pointer is $de10 + 119 * 2 = $defe.
    ld a,[$d8fe]
    cp b
    jr c,:+
    xor a
:
    ld c,a
    inc a
    ld [$d8fe],a
    ld a,c
    add a
    add $10
    ld l,a
    ld h,$de
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld h,d
    ld l,e
    add hl,hl
    add hl,de
    add hl,hl
    push bc
    ld bc,$d004
    add hl,bc
    pop bc
    ld a,[hli]
    cp 6
    jp nc,ReturnAI
    ld a,[hl]
    and a
    jp z,ReturnAI
    ld a,1
    ldh [$ff70],a
    ld hl,$d280
    add hl,de
    ld a,[hl]
    cp 255
    jr nz,.known
    ; allocate(id, 0) returns the index in A.
    push bc
    push de
    xor a
    call Allocate
    pop de
    pop bc
    cp 255
    jp z,RestorePage
.known
    ld c,a
    ld a,b
    add LOW(Strides)
    ld l,a
    ld a,HIGH(Strides)
    adc 0
    ld h,a
    ld b,[hl]
    push de
    ld e,c
    ld d,0
    ld h,d
    ld l,e
    add hl,hl
    add hl,de
    ld de,$da81
    add hl,de
    pop de
    ld a,[hl]
    sub b
    jr c,.due
    jr z,.due
    ld [hl],a
    jp RestorePage
.due
    ; Think consumes the moved pointer and preserves the original call layout.
    ld hl,sp+0
    push hl
    ld a,c
    call Think
    jp RestorePage
.active
    ld hl,$c271
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld hl,sp+1
    xor a
    ld [hli],a
    ld a,$d9
    ld [hli],a
    ld a,1
    ld [hli],a
    ld a,c
    ld [hli],a
    ld a,b
    ld [hli],a
    xor a
    ld [hl],a
    jp DispatchLoop
.indexed
    ld hl,sp+1
    ld a,$10
    ld [hli],a
    ld a,$de
    ld [hli],a
    xor a
    ld [hli],a
    ld a,b
    ld [hli],a
    xor a
    ld [hli],a
    inc a
    ld [hl],a
    jp DispatchLoop
Strides:
    FOR count,121
        IF count < 5
            db count
        ELSE
            db count + count / 3
        ENDC
    ENDR
ScheduleEnd:
    ASSERT @ <= RestorePage

; The three structures are three bytes each. Save full addresses to allow
; the first or second increment to carry into the next page.
MACRO ReadThree
    ld hl,sp+9+2*\1
    ld [hl],e
    inc hl
    ld [hl],d
    ld hl,sp+3*\1
    ld b,d
    ld c,e
    REPT 2
        ld a,[bc]
        ld [hli],a
        inc bc
    ENDR
    ld a,[bc]
    ld [hl],a
    IF \1 < 2
        ld a,d
        add 4
        ld d,a
    ENDC
ENDM

SECTION "Read thinker state",ROMX[Think],BANK[1]
ReadState:
    add sp,-45
    ld hl,sp+43
    ld [hl],e
    inc hl
    ld [hl],d
    dec hl
    dec hl
    ld [hl],a
    ld l,a
    ld h,0
    ld b,h
    ld c,a
    add hl,hl
    add hl,bc
    ld d,h
    ld e,l
    ld hl,sp+40
    ld [hl],e
    inc hl
    ld [hl],d
    ld hl,$d680
    add hl,de
    ld d,h
    ld e,l
    ReadThree 0
    ReadThree 1
    ReadThree 2
    jp $530f
ReadStateEnd:
    ASSERT @ <= $530f

SECTION "Commit thinker state",ROMX[$57f0],BANK[1]
WriteState:
    ld a,1
    ldh [$ff70],a
    FOR k,3
        ld hl,sp+9+2*k
        ld a,[hli]
        ld c,a
        ld b,[hl]
        ld hl,sp+3*k
        REPT 2
            ld a,[hli]
            ld [bc],a
            inc bc
        ENDR
        ld a,[hl]
        ld [bc],a
    ENDR
    jp $582a
WriteStateEnd:
    ASSERT @ <= $582a
