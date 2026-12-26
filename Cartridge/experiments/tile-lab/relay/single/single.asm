; Staging banks in this object are relocated by build_single.py.
DEF Page EQU $d440
DEF Strip EQU $d460
DEF Shade EQU $d47c
DEF Limit EQU $d47d

IF !DEF(LOCAL_STRIPS)
SECTION "Shared mode only", ROMX[$73fc], BANK[1]
Choose:
    ld a,[$c2ff]
    cp 9
    ld e,253
    ld hl,$7b6f
    jr nz,.draw
    ld e,249
    ld hl,Writer
.draw
    call $3ea7
    ds $7413-@,0
ChooseEnd:

SECTION "Pack shared surfaces", ROMX[$41b5], BANK[4]
Encode:
    ld a,[$c2ff]
    cp 9
    ld a,$42
    jp nz,$4000
    ld e,249
    ld hl,Pack
    jp $3ea7
EncodeEnd:
    ASSERT @ <= $4200

; The guard at D440 is free after release_guard. The first 32 bytes
; hold a bank trampoline, the next 32 hold one projected post.
; DF00 belongs to the paired cache throughout the level.
SECTION "Trampoline",ROMX[$5100],BANK[2]
Thunk:
    di
    ld a,450-256
    ld [$2000],a
    ld a,1
    ld [$3000],a
    call Pick
    xor a
    ld [$3000],a
    ld a,249
    ld [$2000],a
    ei
    ret
ThunkEnd:
    ASSERT ThunkEnd-Thunk <= 32
ENDC

SECTION "Shared tile writer", ROMX[$4000], BANK[2]
Writer:
IF !DEF(LOCAL_STRIPS)
    ld hl,Thunk
    ld de,Page
    ld b,ThunkEnd-Thunk
.copy
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.copy
ENDC
    ld e,0
.next
IF DEF(LOCAL_STRIPS)
    ; The grid build locates Pick and the transposed strips in the
    ; writer's bank. E survives the call, L indexes the strip pages.
    call Pick
ELSE
    push de
    call Page
    pop de
ENDC
    ld d,$d0
    ld a,[Limit]
    ld h,a
    ; IDs 0..65 use a static pair. 66..120 use a wall when there
    ; is a terminal face. 121..136 are mixed caps, 137..141 are edges,
    ; and 144+ are relief and deck codes. See encode_cells.py.
    ; Each ID and attribute is published once. H selects whether a
    ; terminal wall exists. If clipped, use its ordinary surface code.
    FOR y,14
        IF y==0 || y==3 || y==4 || y==11 || y==12
            ld b,$4c
        ELIF y==1 || y==2 || y==5 || y==10 || y==13
            ld b,$4d
        ELIF y==6 || y==9
            ld b,$4e
        ELSE
            ld b,$4f
        ENDC
        ld a,[de]
        cp h
        jr c,.static{d:y}
        cp 121
        jr nc,.other{d:y}
IF DEF(LOCAL_STRIPS)
        ld c,l
        ld b,$64+2*y
        ld a,[bc]
ELSE
        ld a,[Strip+2*y]
ENDC
        ld [de],a
        set 1,d
IF DEF(LOCAL_STRIPS)
        inc b
        ld a,[bc]
ELSE
        ld a,[Strip+2*y+1]
ENDC
        ld [de],a
        res 1,d
        jr .advance{d:y}
.other{d:y}
        IF y < 4 || y >=10
            IF DEF(LOCAL_STRIPS)
                push hl
            ENDC
            ld l,($60+20*(y-6*(y>=10))-32*y) & 255
            call .outer
            IF DEF(LOCAL_STRIPS)
                pop hl
            ENDC
        ELIF y>=8
            call .mirror
        ELSE
            call .center
        ENDC
        jr .advance{d:y}
.static{d:y}
        add a
        ld c,a
        IF y == 0 || y == 1 || y == 8 || y == 9
            call .store
        ELSE
            ld a,[bc]
            ld [de],a
            inc c
            set 1,d
            ld a,[bc]
            ld [de],a
            res 1,d
        ENDC
.advance{d:y}
        IF y % 2 == 0
            set 5,e
        ELIF y < 13
            ld a,e
            add 32
            ld e,a
        ENDC
        IF y==7
            inc d
        ENDC
    ENDR
    ld a,e
    sub $a0-1
    ld e,a
    cp 20
    jp nz,.next
.done
    ret
.outer
    cp 144
    jr c,.edge
    cp 148
    jr c,.normal
    cp 151
    jr z,.normal
    cp 152
    jr z,.normal
    cp 207
    jr c,.deck
    cp 233
    jr c,.normal
.deck
    ld a,e
    add l
    ld c,a
    ld b,$de
    ld a,[bc]
    add a
    ld c,a
    ld b,$53
    bit 0,d
    jr z,.store
    set 1,d
    ld a,[de]
    res 1,d
    bit 2,a
    jr nz,.store
    dec b
    jr .store
.mirror
    cp 144
    jr c,.edge
    cp 148
    jr c,.normal
    cp 207
    jr nc,.normal
    cp 151
    jr z,.normal
    cp 152
    jr z,.normal
    add a
    ld c,a
    ld b,$51
    set 1,d
    ld a,[de]
    bit 2,a
    jr z,.warm
    dec b
.warm
    and 32
IF DEF(LOCAL_STRIPS)
    push hl
ENDC
    ld l,a
    inc c
    ld a,[bc]
    xor l
IF DEF(LOCAL_STRIPS)
    pop hl
ENDC
    ld [de],a
    res 1,d
    dec c
    ld a,[bc]
    ld [de],a
    ret
.center
    cp 144
    jr c,.edge
.normal
    add a
    ld c,a
    ld b,$50
.store
    ld a,[bc]
    ld [de],a
    inc c
    set 1,d
    ld a,[bc]
    ld [de],a
    res 1,d
    ret
.edge
    cp 137
    jr nc,.always
    bit 5,h
    jr z,.cap
    ; No terminal face. Resolve the ordinary material group instead.
    push bc
    sub 121
    ld c,a
    ld b,$50
    ld a,[bc]
    pop bc
    ld c,a
    jr .store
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
    ld c,a
    cp 16
    ld a,[Shade]
    jr c,.tint
    res 6,a
.tint
    add c
    ld c,a
    ld b,$51
    jr .store

IF !DEF(LOCAL_STRIPS)
; Replace pack_fast_aligned in Shared Tiles only. Store the surface
; code and keep the original water states for the contour code.
Pack:
    ld e,0
.next
    ld h,$d4
    ld a,e
    add $a8
    ld l,a
    ld a,[hl]
    add $d8
    ld l,a
    ld h,$50
    ld b,[hl]
    ld h,$d4
    ld a,e
    add a
    add $80
    ld l,a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,3
    bit 4,h
    jr z,.src
    ld a,1
.src
    ld [$4000],a
    ld d,$d0
    FOR y,14
        ld a,[hli]
        swap a
        or [hl]
        inc hl
        ld c,a
        ld a,[bc]
        ld [de],a
        IF y>=8
            ; Preserve neutral vs warm and give relief_pass a clear
            ; mirror bit. Raw dry interiors are exactly 144 or 148.
            set 1,d
            ld [de],a
            res 1,d
        ENDC
        IF y % 2 == 0
            set 5,e
        ELIF y < 13
            ld a,e
            add 32
            ld e,a
        ENDC
        IF y==7
            inc d
        ENDC
    ENDR
    ld a,e
    sub $a0-1
    ld e,a
    cp 20
    jp nz,.next
    xor a
    ld [$4000],a
    ret
ENDC
WriterEnd:
    ASSERT @ <= $4400
IF DEF(LOCAL_STRIPS)
SECTION "Choose local post",ROMX[$4800],BANK[2]
ELSE
SECTION "Choose preprojected post",ROMX[$4800],BANK[3]
ENDC
Pick:
    ld h,$d4
    ld a,e
    add $e0
    ld l,a
    ld a,[hl]
    and a
    jr nz,.face
    ld a,121
    ld [Limit],a
    ld a,$a0
    ld [Shade],a
    ret
.face
    ld d,a
    ld a,66
    ld [Limit],a
    ld a,e
    add $a8
    ld l,a
    ld a,[hl]
    ld l,a
    ld h,$49
    ld a,[hl]
    bit 7,d
    jr z,.side
    inc a
.side
    ld b,a
    ld h,$4a
    ld l,d
    ld a,[hl]
    ld d,a
    and $c0
    rlca
    rlca
    add a
    or $a0
    ld c,a
    ld a,b
    and $fe
IF DEF(LOCAL_STRIPS)
    cp $58
ELSE
    cp $54
ENDC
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
    ld c,a
    ld a,[bc]
IF DEF(LOCAL_STRIPS)
    ld l,a
ELSE
    ; 256 records aligned to 32 bytes, at 6000..7fff
    rrca
    rrca
    rrca
    ld h,a
    and $e0
    ld l,a
    ld a,h
    and $1f
    or $60
    ld h,a
    ld de,Strip
    REPT 28
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
ENDC
    ret
PickEnd:
    ASSERT @ <= $4900
