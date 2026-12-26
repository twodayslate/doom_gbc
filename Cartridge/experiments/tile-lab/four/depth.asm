; v90 profiling only. RGBDS bank numbers here index the patch file.
; In the live ROM, bank 1 below corresponds to 234, bank 2 to 236
; and bank 3 to upper bank 256. See depth.py.
IF DEF(PAIRED)
    DEF DIRECTORY EQU $5000
    DEF FIELDS EQU 6
ELSE
    DEF DIRECTORY EQU $7400
    DEF FIELDS EQU 4
ENDC
SECTION "Install call", ROMX[$76c1], BANK[1]
    call Install
    ds 5,0
SECTION "Render call", ROMX[$7b01], BANK[1]
    jp TryDepth
SECTION "Resume switches", ROMX[$7fea], BANK[2]
Switches:
    add sp,-65
    jp $7404  ; draw_shared_tiles, followed by the live panel compositor

SECTION "Install", ROMX[$7fc5], BANK[1]
Install:
    ld a,[$c2ff]
    cp 9
    jr nz,.stock
    ld a,[$c196]
    and a
    jr nz,.stock
    ld hl,TransferEnd-Transfer
    push hl
    ld hl,$df00
    push hl
    ld de,.ptr
    ld bc,0
    call $1516
    ret
.ptr
    db 0
    dw $f200
.stock
    ld e,$e8
    ld hl,$6e18
    jp $3ea7
InstallEnd:
SECTION "Fast color alignment padding", ROMX[$4150], BANK[1]
TryDepth:
    ld a,[$c2ff]
    cp 9
    jr nz,.miss
    ld a,[$c196]
    and a
    jr nz,.miss
    ld a,[$c2fe]
    and a
    jr nz,.miss
    call Transfer
    jr z,DepthHit
.miss
    ld e,$e9
    ld hl,$7e8a
    call $3ea7
IF DEF(PAIRED)
    jp Fallback
ELSE
    jp $7b09
ENDC
DepthHit:
    ; Step triples staged in SRAM3. Restore clip counts, active records
    ; and signed support height for all 20 lanes in WRAM7.
    ldh a,[$ff70]
    push af
    ld a,7
    ldh [$ff70],a
    ld hl,$a700
    ld de,$d3c0
    ld b,20
.count
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.count
    ld c,0
.post
    ld a,c
    rrca
    rrca
    rrca
    add $c0
    ld e,a
    ld d,$d3
    ld a,[de]
    and a
    jr z,.next
    ld b,a
    ld a,1
    ld [$ce04],a
    push bc
.steps
    ld a,c
    add $40
    ld e,a
    ld d,$d5
    ld a,[hli]
    ld [de],a
    ld a,c
    add a
    ld d,0
    rl d
    add $80
    ld e,a
    ld a,d
    adc $d2
    ld d,a
    ld a,[hli]
    ld [de],a
    inc de
    ld a,[hli]
    ld [de],a
    inc c
    dec b
    jr nz,.steps
    pop bc
.next
    ld a,c
    add 8
    ld c,a
    cp 160
    jr nz,.post
    xor a
    ld [$4000],a
    pop af
    ldh [$ff70],a
IF DEF(PAIRED)
    ; The codebook decoder restores its own light ramp.
    ld a,[$d443]
    ld [$d4f8],a
ELSE
    ld a,[$d443]
    ld hl,$c2fb
    cp [hl]
    jr z,.done
    ld [hl],a
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,$72bd
    add hl,de
    push hl
    ld hl,$0105
    push hl
    call $0eac
    add sp,4
.done
ENDC
    ld hl,$d1bc
    ld [hl],1
    ld e,$ec
    ld hl,Switches
    call $3ea7
    jp $7b2c
IF DEF(PAIRED)
Fallback:
    ; Clear after raster so misses cannot reuse a stale codebook pointer.
    ld hl,$d4f8
    ld [hl],0
    jp $7b09
ENDC
TryEnd:
    ASSERT TryEnd <= $4200

SECTION "Ninth bit transfer", ROMX[$7200], BANK[3]
LOAD "Dormant span kernel",WRAMX[$df00],BANK[2]
Transfer:
IF DEF(PAIRED)
    ld a,242
ELSE
    xor a
ENDC
    call .map
    call Search
    call .restore
    ret nz
    ld a,3
    ld [$4000],a
    call .record
    ld hl,$d441
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ; Restore native distance in world units to each pair of half-columns.
    ld de,$c1b8
    ld b,20
.depth
    ld a,[hli]
    ld c,0
    add a
    rl c
    add a
    rl c
    ld [de],a
    inc de
    push af
    ld a,c
    ld [de],a
    inc de
    pop af
    ld [de],a
    inc de
    ld a,c
    ld [de],a
    inc de
    dec b
    jr nz,.depth
    ; Material, tangent and face are separate 20-byte vectors.
    ld de,$d4a8
    call .row
    ld e,$c0
    call .row
    ld e,$e0
    call .row
    call .restore
    call .record
    ld de,$a700
    ld a,[hli]
    ld b,a
.clip
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.clip
    call .restore
IF DEF(PAIRED)
    xor a
    ret
ELSE
    ; Keep interrupt service points between groups of rows.
    ld de,$d000
    call .plane
    ld de,$d200
    call .plane
    xor a
    ret
.plane
    ld c,2
.half
    call .record
    ld b,7
.rows
    push bc
    call .row
    pop bc
    ld a,e
    add 12
    ld e,a
    jr nc,.noCarry
    inc d
.noCarry
    dec b
    jr nz,.rows
    call .restore
    dec c
    jr nz,.half
    ret
ENDC
.row
    ld b,20
.loop
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.loop
    ret
.record
    ld a,[$d440]
.map
    di
    ld [$2000],a
    ld a,1
    ld [$3000],a
    ret
.restore
    push af
    xor a
    ld [$3000],a
    ldh a,[$ff90]
    ld [$2000],a
    pop af
    ei
    ret
TransferEnd:
ENDL
SECTION "Exact camera and state check", ROMX[$7300], BANK[3]
Search:
    ; x-low xor y-low xor heading xor sector 4 ceiling selects a
    ; bucket. Confirm the full key and all live sector heights below.
    ld a,[$c182]
    ld hl,$c184
    xor [hl]
    ld hl,$c197
    xor [hl]
    ld hl,$c521
    xor [hl]
    ld l,a
    ld h,0
    add hl,hl
    ld de,DIRECTORY
    add hl,de
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,h
    and a
    jr nz,.bucket
    or 1
    ret
.bucket
    ld b,[hl]
    inc hl
.scan
    push hl
    ld de,$c182
    ld c,4
.xy
    ld a,[de]
    cp [hl]
    jr nz,.reject
    inc hl
    inc de
    dec c
    jr nz,.xy
    FOR reg,0,4
        IF reg==0
            ld a,[$c197]
        ELIF reg==1
            ld a,[$c1af]
        ELIF reg==2
            ld a,[$c2d9]
        ELSE
            ld a,[$c521]
        ENDC
        cp [hl]
        jr nz,.reject
        inc hl
    ENDR
    pop de
    ld de,$d440
    REPT FIELDS
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,$c500
    ld b,85
.verify
    ld a,[de]
    cp [hl]
    ret nz
    inc de
    inc hl
    ld a,[de]
    cp [hl]
    ret nz
    inc hl
    ld a,e
    add 7
    ld e,a
    jr nc,.noCarry
    inc d
.noCarry
    dec b
    jr nz,.verify
    ret
.reject
    pop hl
    ld de,10+FIELDS
    add hl,de
    dec b
    jr nz,.scan
    or 1
    ret
SearchEnd:

IF DEF(PAIRED)
; The joint directory checks both pointers once. A hit leaves the map bank
; and address on the stack, exactly as the original codebook reader expects.
SECTION "Paired map dispatch", ROMX[$443b], BANK[4]
Paired:
    ld a,[$d4f8]
    and a
    jp z,$44ea
    push af
    ld hl,$d444
    ld a,[hli]
    ld c,a
    ld b,[hl]
    push bc
    jp $503b
PairedEnd:
ENDC
