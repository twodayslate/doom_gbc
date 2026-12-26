; Bank 118 grid tile writer. Assembled in bank 1, installed by build95.py.
; E contains the column in its low five bits. L selects a vertical wall
; strip and H is its lower tag bound (121 disables that interval).
DEF Shade EQU $d47c
; In the reordered path each step changes one bit in the address.
MACRO STEP_ROW
    IF n>0
        IF y>=8 && prev<8
            inc d
        ENDC
        IF ((y ^ prev) & 7) == 1
            IF y & 1
                set 5,e
            ELSE
                res 5,e
            ENDC
        ELIF ((y ^ prev) & 7) == 2
            IF y & 2
                set 6,e
            ELSE
                res 6,e
            ENDC
        ELIF ((y ^ prev) & 7) == 4
            IF y & 4
                set 7,e
            ELSE
                res 7,e
            ENDC
        ELIF (y ^ prev) & 7
            ASSERT !DISPATCH
            ld a,e
            add 32
            ld e,a
        ENDC
    ENDC
    REDEF prev EQU y
ENDM

; Rows 8 and 9 can inherit a palette bit and a horizontal flip.
; Assemble this helper into available space for each code layout.
MACRO MIRROR
Mirror:
    cp 148
    jp c,Normal
    cp 207
    jp nc,Normal
    cp 151
    jp z,Normal
    cp 152
    jp z,Normal
    add a
    ld c,a
    ld b,$51
    set 1,d
    ld a,[de]
    bit 2,a
    jr z,.warm
    dec b
.warm
    bit 5,a
    ; INC C would destroy Z, so address the attribute with SET.
    set 0,c
    ld a,[bc]
    jr z,.straight
    xor 32
.straight
    ld [de],a
    res 1,d
    dec c
    ld a,[bc]
    ld [de],a
    ret
ENDM

MACRO STATIC_CELL
.static{d:y}
        add a
        ld c,a
        ld b,phase
.store{d:y}
        ld a,[bc]
        ld [de],a
        inc c
        set 1,d
        ld a,[bc]
        ld [de],a
        res 1,d
ENDM

MACRO WALL_CELL
.wall{d:y}
        ld c,l
        ld b,$64+2*y
        ld a,[bc]
        ld [de],a
        set 1,d
        inc b
        ld a,[bc]
        ld [de],a
        res 1,d
ENDM

SECTION "Tile writer", ROMX[$4000], BANK[1]
Writer:
    ld e,0
Next:
    ld h,$d4
    ld a,e
    add $e0
    ld l,a
    ld a,[hl]
    and a
    jp z,Partial
    ld d,a
    IF LOOKUP
        ; The phase byte is exactly 32 bytes below the face. build95
        ; rotates both lookup tables so its bits can be used in place.
        res 5,l
        ld a,[hl]
        and 60
        ld c,a
    ENDC
    ld a,e
    add $a8
    ld l,a
    ld l,[hl]
    ld h,$49
    ; The top bit of the face picks the odd material page.
    ld a,d
    rlca
    ld a,[hl]
    adc 0
    ld b,a
    ld h,$4a
    ld l,d
    IF LOOKUP
        ld a,[hl]
        or c
    ELSE
        ld d,[hl]
        ld a,d
        and $c0
        rlca
        rlca
        add a
        or $a0
        ld c,a
        ld a,b
        and $fe
        cp $58
        ld a,c
        jr nz,.shade
        add $40
.shade
        ld [Shade],a
        ld a,e
        add $c0
        ld l,a
        ld h,$d4
        ld a,[hl]
        and 60
        rrca
        rrca
        or d
    ENDC
    ld c,a
    ld a,[bc]
    ld l,a
    ld h,66
Row:
    ld d,$d0
    ; Visit each row exactly once. The two output planes are disjoint
    ; and no lookup reads a previously written row. Use screen Y for
    ; all addresses, palette selection and texture phase.
    IF DISPATCH
        FOR n,14
            IF n<8
                DEF row{d:n} EQU n ^ (n >> 1)
            ELIF n<10
                DEF row{d:n} EQU n+4
            ELSE
                DEF row{d:n} EQU 9 ^ ((n-10) ^ ((n-10) >> 1))
            ENDC
        ENDR
        ; 0,1,3,2,6,7,5,4 | 12,13,9,8,10,11
    ELSE
        FOR n,14
            DEF row{d:n} EQU n
        ENDR
    ENDC
    FOR n,14
        REDEF y EQU row{d:n}
        IF y==0 || y==3 || y==4 || y==11 || y==12
            REDEF phase EQU $4c
        ELIF y==1 || y==2 || y==5 || y==10 || y==13
            REDEF phase EQU $4d
        ELIF y==6 || y==9
            REDEF phase EQU $4e
        ELSE
            REDEF phase EQU $4f
        ENDC
        STEP_ROW
        IF n==11
            ; Keep the return probe at the same PC in every build.
            jp Resume
Partial:
    ld h,121
    IF !LOOKUP
        ld a,$a0
        ld [Shade],a
    ENDC
    jp Row

            IF !DISPATCH
                MIRROR
            ENDC
            ASSERT @ <= $4430
            ds $4430-@,$ff
Finish:
            ret
Resume:
        ENDC
        IF DISPATCH && n>0
Read{d:y}:
        ENDC
        ld a,[de]
        IF DISPATCH && y>=11
            ; Most cells below the horizon are either a join or a
            ; projected deck. Check those first, then the general case.
            cp 142
            jr z,.join{d:y}
            jr c,.low{d:y}
            cp 156
            jr z,.deck{d:y}
            jr .high{d:y}
.low{d:y}
        ENDC
        cp h
        jr c,.static{d:y}
        cp 121
        IF DISPATCH && n==0
            jp c,Fast
        ELSE
            jr c,.wall{d:y}
        ENDC
        IF DISPATCH
            IF y>=11
                jr .edge{d:y}
.high{d:y}
            ELSE
                cp 142
                jr z,.join{d:y}
                IF y<4
                    cp 148
                    jr z,.deck{d:y}
                ENDC
            ENDC
        ENDC
        cp 144
        jr c,.edge{d:y}
        IF y<4 || y>=10
            ld c,a
            ld b,$4b
            ld a,[bc]
            and a
            jr nz,.normal{d:y}
.deck{d:y}
            ld a,e
            add ($60+20*(y-6*(y>=10))-32*y) & 255
            ld c,a
            ld b,$de
            ld a,[bc]
            add a
            ld c,a
            ld b,$53
            IF y>=10
                set 1,d
                ld a,[de]
                bit 2,a
                IF LOOKUP
                    jr nz,.ramp{d:y}
                    dec b
.ramp{d:y}
                    inc c
                    ld a,[bc]
                    ld [de],a
                    res 1,d
                    dec c
                    ld a,[bc]
                    ld [de],a
                    jr .advance{d:y}
                ELSE
                    res 1,d
                    jr nz,.store{d:y}
                    dec b
                    jr .store{d:y}
                ENDC
            ELSE
                jr .store{d:y}
            ENDC
        ELIF y>=8
            call Mirror
            jr .advance{d:y}
        ELSE
            add a
        ENDC
        IF y<8 || y>=10
.normal{d:y}
            ld c,a
            ld b,$50
            jr .store{d:y}
        ENDC
.edge{d:y}
        IF !DISPATCH
            cp 142
            jr z,.join{d:y}
        ENDC
        ld b,phase
        call Edge
        jr .store{d:y}
.join{d:y}
        set 1,d
        ld a,[de]
        ld c,a
        ld b,$47
        ld a,[bc]
        ld [de],a
        dec b
        res 1,d
        ld a,[bc]
        ld [de],a
        jr .advance{d:y}
        ; Favor wall fall-through in the middle. Static cells win the
        ; other rows after subtracting the dedicated wall stream.
        IF DISPATCH && y>=8 && y<=10
            STATIC_CELL
            jr .advance{d:y}
            WALL_CELL
        ELSE
            IF !DISPATCH || n>0
                WALL_CELL
                jr .advance{d:y}
            ENDC
            STATIC_CELL
        ENDC
.advance{d:y}
    ENDR
Column:
    ld a,e
    sub (prev & 7)*32-1
    ld e,a
    cp 20
    jp nz,Next
    jp Finish

Edge:
    cp 137
    jr nc,.always
    bit 5,h
    jr z,.cap
    sub 121
    ld c,a
    push bc
    ld b,$50
    ld a,[bc]
    pop bc
    ld c,a
    ret
.cap
    sub 121
    and 8
    add 40
    jr .profile
.always
    sub 137
    add a
    add a
    add a
.profile
    IF LOOKUP
        ; Very few edges actually consume the shade. Read the face
        ; through an indexed table here, leaving the common path alone.
        ld b,a
        ld a,e
        or $e0
        push hl
        ld h,$d4
        ld l,a
        ld l,[hl]
        ld h,$4a
        ld a,[hl]
        and 3
        add a
        or $a0
        ld c,a
        ld a,b
        cp 16
        jr nc,.plain
        ld a,l
        and a
        jr z,.plain
        ld a,e
        and $1f
        add $a8
        ld l,a
        ld h,$d4
        ld l,[hl]
        ld h,$49
        ld a,[hl]
        cp $58
        jr nz,.plain
        set 6,c
.plain
        pop hl
        ld a,b
    ELSE
        ld c,a
        cp 16
        ld a,[Shade]
        jr c,.tint
        res 6,a
.tint
    ENDC
    add c
    ld c,a
    ld b,$51
    ret

Normal:
    add a
    ld c,a
    ld b,$50
    ld a,[bc]
    ld [de],a
    inc c
    set 1,d
    ld a,[bc]
    ld [de],a
    res 1,d
    ret

WriterEnd:
    ASSERT @ <= $4600

; A wall at row zero starts a consecutive run. C holds the strip index,
; HL holds the lower bound and count (66,55). Unsigned subtraction also
; rejects tags below 66. A failed check restores L and reruns that row.
SECTION "Wall stream", ROMX[$4800], BANK[1]
Fast:
IF DISPATCH
    ld c,l
    ld l,55
    ; Split the stream around the material page. Each half has its
    ; own short branches to the corresponding general row reader.
    FOR n,14
        REDEF y EQU row{d:n}
        IF n==7
            MIRROR
            ASSERT @ <= $4900
SECTION "Remaining walls", ROMX[$4924], BANK[1]
Remainder:
        ENDC
        STEP_ROW
        IF n>0
            ld a,[de]
            sub h
            cp l
            jr nc,Recover{d:y}
        ENDC
        ld b,$64+2*y
        ld a,[bc]
        ld [de],a
        set 1,d
        inc b
        ld a,[bc]
        ld [de],a
        res 1,d
        IF n==6 || n==13
            IF n==6
                jp Remainder
                REDEF first EQU 1
            ELSE
                jp Column
                REDEF first EQU 7
            ENDC
            FOR k,first,n+1
                REDEF r EQU row{d:k}
Recover{d:r}:
                ld l,c
                jp Read{d:r}
            ENDR
        ENDC
    ENDR
ENDC
FastEnd:
    ASSERT @ <= $4a00
