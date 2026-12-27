; Intersect the actor with moving door leaves, after the regular depth
; test. Distant silhouettes use the same native lanes as grille occlusion.
; Ordinary opaque walls and lower-edge clipping remain in actor_video.c.
DEF DepthTable EQU $4d00
DEF Clip EQU $b300
DEF Depth EQU $b330
DEF Enabled EQU $b329
DEF Partial EQU $b32a
DEF Height EQU $b358
DEF Top EQU $b359
DEF Bottom EQU $b35a
DEF Left EQU $b35b
DEF Cols EQU $b35c
DEF Cuts EQU $b360
DEF Far EQU 6    ; $3ea7's return address, bank save, and RST $20

; The small immutable tile pool cannot change masks per placement. Send
; intersecting actors back to the existing full slot path as wall_cover
; normally does for partially covered strips. Fully hidden actors succeed
; without using OAM or evicting a tile slot.
SECTION "Small slot coverage",ROMX[$4a32],BANK[1]
Small:
    call SmallGate
    sub 2
    jp z,$4e14
    add 2
    ld c,a
    xor a
    ld [$dd56],a
    ld hl,sp+$29
    ld a,[hl]
    add a
    add a
    ld [$dd54],a
    ld a,c
    and a
    jr nz,$4a51
    inc a
    jp $4e14
SmallEnd:
    ASSERT @ <= $4a51

SECTION "Bypass idle actors",ROMX[$7ff1],BANK[1]
SmallGate:
    ld b,a
    ld a,[$c1b1]
    inc a
    ld a,b
    ret z
    ld hl,TrySmall
    ld e,109
    jp $3ea7
SmallGateEnd:
    ASSERT @ <= $8000

; Frame locals in bank 241 put_object. Preserve the original zero-
; coverage return, mask mode, resident slot and source pointers.
SECTION "Door sprite coverage",ROMX[$4f99],BANK[1]
Cover:
    and a
    jp z,$4f26
    ld b,a
    ld a,[$c1b1]
    inc a
    ld a,b
    jr z,.ordinary
    ld hl,Try
    ld e,109
    call $3ea7
    and a
    jp z,$4f26
.ordinary
    ld hl,sp+$31
    ld [hl],a
    ld hl,sp+$37
    ld a,[hl]
    ld c,a
    add a
    add c
    ld c,a
    ld a,[hl]
    add $70
    ld hl,sp+$38
    ld [hli],a
    ld [hl],$dd
    inc hl
    ld a,c
    add $60
    ld [hli],a
    ld [hl],$dd
CoverEnd:
    ASSERT @ <= $4fce

; Bank 1 contains the already wall- and floor-masked native strip data.
SECTION "Door sprite upload",ROMX[$521d],BANK[1]
Stage:
    ld a,[$c1b1]
    inc a
    jr nz,.active
    ld a,5
    ldh [$ff70],a
    ld hl,sp+$25
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld [hl],1
    jr .reload
.active
    ld hl,Upload
    ld e,109
    call $3ea7
.reload
    ; Record clip[slot], mixed[slot] and, if needed, the mask pointer.
    ld hl,sp+$24
    ld a,[hld]
    add $74
    ld c,a
    ld b,$dd
    dec hl
    ld a,[hli]
    ld [bc],a
    ld a,c
    add 4
    ld c,a
    ld a,[hli]
    ld [bc],a
    and a
    jr z,$5276
    ld a,[hl]
    add a
    add a
    add a
    add $7c
    ld hl,sp+$3a
    ld [hli],a
    ld [hl],$dd
StageEnd:
    ASSERT @ <= $5262

SECTION "Per-lane door sprite coverage",ROMX[$5600],BANK[1]
Sprites:
TrySmall:
    ld a,b
    cp 1
    ret nz
    call Setup
    jr nz,NoSmall
    ld hl,sp+Far+$2a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,3
    add hl,de
    ld a,[hli]       ; Billboard.x
    ld b,a
    inc hl
    ld a,[hli]       ; foot
    ld c,a
    ld de,5
    add hl,de
    ld a,[hli]       ; depth
    ld e,a
    ld a,[hli]
    ld d,a
    ld a,[hli]       ; cols, rows
    ld [Cols],a
    ld a,[hl]
    call Classify
    jr Exit
NoSmall:
    ld a,1
    jr Exit

Try:
    call Setup
    jr nz,Pass
    push bc
    ld hl,sp+Far+2+$43
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,sp+Far+2+$33
    ld b,[hl]
    ld hl,sp+Far+2+$3e
    ld c,[hl]
    ld hl,sp+Far+2+$20
    ld a,[hli]
    ld [Cols],a
    ld a,[hl]
    call Classify
    pop bc
    and a
    jr z,Exit
    dec a
    jr z,Pass
    ; Partial. Force restaging even for the same pose. A shared slot
    ; cannot change on this page, so the original code will try another.
    ld [Partial],a
    ld hl,sp+Far+$37
    ld a,[hl]
    add $70
    ld l,a
    ld h,$dd
    ld [hl],0
Pass:
    ld a,b
Exit:
    ld b,a
    xor a
    ld [$4000],a
    ld a,b
    ret

Setup:
    ld a,1
    ld [$4000],a
    xor a
    ld [Partial],a
    ld a,[Enabled]
    dec a
    ret nz
    ld a,[$c196]
    and a
    ret nz
    ld a,[$c2ff]
    cp 9
    ret

; Input B screen center, C foot, DE true depth, A strip rows.
; Output 0 hidden, 1 unmodified, 2 partial. Unlike a center-point test,
; a strip spanning an opening edge can have up to three distinct cuts.
Classify:
    swap a
    ld [Height],a
    ld h,a
    ld a,c
    sub h
    ld [Top],a
    ld a,[$ce09]
    cp c
    jr c,:+
    ld a,c
:
    ld [Bottom],a
    ld a,[Cols]
    add a
    add a
    ld h,a
    ld a,b
    sub h
    ld [Left],a
    cp 192            ; X below 0, at most 64 pixels off the display
    jr c,:+
    xor a
:
    srl a
    srl a
    ld c,a
    ld a,b
    add h
    dec a
    cp 160
    jr c,:+
    ld a,159
:
    srl a
    srl a
    inc a
    ld b,a
    ld a,c
    cp b
    jr nc,.empty
    ld hl,$ff00      ; H min, L max cutoff
.lane
    push hl
    ld h,HIGH(Clip)
    ld l,c
    ld a,[hl]
    and a
    jr z,.ready
    ld a,c
    add LOW(Depth)
    ld l,a
    ld a,[hl]
    add a
    ld l,a
    ld h,HIGH(DepthTable)
    ld a,[hli]
    sub e
    ld a,[hl]
    sbc d
    ld a,0
    jr nc,.ready
    ld h,HIGH(Clip)
    ld l,c
    ld a,[hl]
    add a
    add a
.ready
    ld h,a
    ld a,c
    add LOW(Cuts)
    ld l,a
    ld a,h
    ld h,HIGH(Cuts)
    ld [hl],a
    pop hl
    cp h
    jr nc,:+
    ld h,a
:
    cp l
    jr c,:+
    ld l,a
:
    inc c
    ld a,c
    cp b
    jr c,.lane
    ld a,[Bottom]
    cp h
    jr c,.empty
    jr z,.empty
    ld a,l
    and a
    jr z,.full
    ld a,[Top]
    bit 7,a
    jr nz,.part
    cp l
    jr nc,.full
.part
    ld a,2
    ret
.full
    ld a,1
    ret
.empty
    xor a
    ret

Upload:
    ld a,1
    ld [$4000],a
    ld a,[Partial]
    and a
    jr z,.resident
    ld hl,sp+Far+$24
    ld a,[hl]
    add a
    add a
    add $d0
    ld h,a
    ld l,0
    ld a,[Cols]
    ld b,a
    ld a,[Left]
    ld c,a
.column
    push bc
    push hl
    ld a,c
    and 3
    add a
    add a
    add LOW(Masks)
    ld e,a
    ld d,HIGH(Masks)
    ld a,c
    srl a
    srl a
    ld c,a
    ld b,3
.lane
    ld a,c
    cp 40
    jr nc,.skip
    push hl
    ld a,c
    add LOW(Cuts)
    ld l,a
    ld h,HIGH(Cuts)
    ld a,[hl]
    pop hl            ; staged address
    push hl
    push bc
    and a
    jr z,.none
    ld c,a
    ld a,[de]
    ld b,a
    ld a,[Top]
    bit 7,a
    jr nz,.negative
    cp c
    jr nc,.none
.negative
    sub c
    cpl
    inc a
    ld c,a
    ld a,[Height]
    cp c
    jr nc,:+
    ld c,a
:
    ld a,b
    inc a
    jr z,.none
.erase
    ld a,[hl]
    and b
    ld [hli],a
    ld a,[hl]
    and b
    ld [hli],a
    dec c
    jr nz,.erase
.none
    pop bc
    pop hl
.skip
    inc e
    inc c
    ld a,c
    and 63
    ld c,a
    dec b
    jr nz,.lane
    pop hl
    ld a,[Height]
    add a
    ld e,a
    ld d,0
    add hl,de
    pop bc
    ld a,c
    add 8
    ld c,a
    dec b
    jr nz,.column
    xor a
    jr .store
.resident
    ld a,1
.store
    ld b,a
    xor a
    ld [$4000],a
    ld a,5
    ldh [$ff70],a
    ld hl,sp+Far+$25
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld [hl],b
    ret
    ds $5800-@,0
Masks:
    db $0f,$f0,$ff,0
    db $1f,$e1,$fe,0
    db $3f,$c3,$fc,0
    db $7f,$87,$f8,0
SpritesEnd:
    ASSERT @ <= $5a00
