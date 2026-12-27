; v100 rapid_objects, bank 241. The caller has already checked i
; against seen_count (<=6) and used against the 40-strip OAM limit.
; Offsets here refer to its unchanged 69-byte SDCC frame.
DEF skip EQU $5ecb
DEF project EQU $56e4

SECTION "Visible actor scan",ROMX[$54dd],BANK[1]
Scan:
    ; Both Seen and Projection are nine bytes. Their six-entry
    ; arrays lie entirely within C2xx and DBxx respectively.
    ld hl,sp+68
    ld a,[hl]
    ld e,a
    add a
    add a
    add a
    add e
    ld c,a
    add $0c                 ; G.seen[i].screen
    ld l,a
    ld h,$c2
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ; One unsigned check accepts exactly [-32,192), excluding
    ; the -128 sentinel too. Keep both copies of x for projection.
    add 32
    ld b,a
    ld a,d
    adc 0
    jp nz,skip
    ld a,b
    cp 224
    jp nc,skip
    ld hl,sp+59
    ld a,e
    ld [hli],a
    ld [hl],d
    ld hl,sp+63
    ld [hli],a
    ld [hl],d

    ld a,c
    add 8
    ld e,a
    ld d,$c2
    ld hl,sp+24
    ld [hli],a              ; v
    ld [hl],d
    inc hl
    inc e
    inc e
    ld a,[de]
    ld [hli],a              ; depth
    inc e
    ld a,[de]
    ld [hli],a
    ld a,e
    add 3
    ld e,a
    ld a,[de]
    ld [hl],a               ; kind
    inc e
    ld hl,sp+46
    ld a,e
    ld [hli],a              ; &v->pose
    ld [hl],d
    inc a
    ld hl,sp+43
    ld [hli],a              ; &v->floor
    ld [hl],d
    ; A fresh world cannot read or write a cached projection.
    ld hl,sp+65
    ld a,[hl]
    and a
    jp z,project

    ; The still-camera path may write a new projection even on
    ; a miss. Supply each field pointer before checking previous.
    ld hl,sp+61
    ld a,c
    ld [hli],a
    ld [hl],0
    add $80
    ld b,$db
    ld hl,sp+29
    ld [hli],a              ; &q->image, three bytes
    ld [hl],b
    add 2
    REPT 6
        inc hl
        inc a
        ld [hli],a
        ld [hl],b
    ENDR
    ld hl,sp+68
    ld a,[hl]
    add LOW(Bits)
    ld l,a
    ld h,HIGH(Bits)
    ld a,[hl]
    ld hl,sp+45
    ld [hl],a
    ld hl,sp+23
    and [hl]
    jp nz,$5642             ; existing comparison expects HL = SP+23
    jp project
Bits:
    db 1,2,4,8,16,32
ScanEnd:
    ASSERT HIGH(Bits) == HIGH(ScanEnd - 1)
    ASSERT @ <= $5642
