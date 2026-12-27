; A stationary camera can switch between single and paired samples when a
; leaf stops moving. Keep the two nearest distinct grille depths, and test
; their visibility against the actual opaque buffers after projection.
; Key=1 is the ordinary projector, Key=2 the unoccluded shadow with clips.
DEF Count EQU $a740
DEF Active EQU $ce02
DEF Key EQU $a780
DEF Depth EQU $c1b8
DEF Sector EQU $c500+8*72
DEF Armed EQU $a7db
DEF Raw EQU $a7dc
DEF Pass EQU $d6fd
DEF RearValid EQU $a7f0
DEF Deferred EQU $a8d0 ; SRAM1, after the 720-byte shadow

SECTION "Depth independent masks", ROMX[$5000], BANK[1]
Reuse:
    ld hl,Key
    ld a,[hli]
    cp 2
    jp nz,ProjectCheck
    ; Even identical depth data must not implicitly reuse an uncut mask
    ; when the renderer stops supplying fresh clipping information.
    ld a,[Armed]
    dec a
    jr nz,.invalidate
    ld a,[$c196]
    and a
    jr nz,.invalidate
    ld a,[$c2ff]
    cp 9
    jr nz,.invalidate
    FOR field,$c182,$c186
        ld a,[field]
        cp [hl]
        jr nz,.invalidate
        inc l
    ENDR
    ld a,[$c197]
    cp [hl]
    jr nz,.invalidate
    inc l
    ld a,[$c2d9]
    cp [hl]
    jr nz,.invalidate
    inc l
    ld a,[$c0ba]
    cp [hl]
    jr nz,.invalidate
    inc l
    ld a,[Sector]
    cp [hl]
    jr nz,.invalidate
    inc l
    ld a,[Sector+1]
    cp [hl]
    jr nz,.invalidate
    inc l
    ld a,[Count]
    cp [hl]
    jp z,ProjectClipHit
.invalidate
    xor a
    ld [Key],a
    jp ProjectCheck

; The original Miss path already saved all 80 depth bytes at Key+11.
; Clear only the temporary projector input and restore it before its exit.
; A valid rear proof may return early, so never take over that case.
Start:
    ld a,[Key]
    dec a
    jr nz,.normal
    ld a,[Armed]
    dec a
    jr nz,.normal
    ld a,[Pass]
    cp 2
    jr nz,.normal
    ld a,[RearValid]
    and a
    jr nz,.normal
    ld a,2
    ld [Key],a
    ld hl,Depth
    ld a,$7f
    REPT 80
        ld [hli],a
    ENDR
.normal
    xor a
    ld [Raw],a
    ld [Active],a
    ret

Done:
    ld a,[Key]
    cp 2
    jr nz,.ordinary
    ld hl,Key+11
    ld de,Depth
    ld b,4
.loop
    REPT 20
        ld a,[hli]
        ld [de],a
        inc de
    ENDR
    dec b
    jr nz,.loop
.ordinary
    ld a,[Active]
    jp ProjectAfter+3

Tag:
    ld a,[Key]
    ld c,a
    ld a,1
    ld [Raw],a
    ld [$4000],a
    ld a,c
    ld [Deferred],a
    jp ProjectTagged

; HL = uncut layer, DE = output, C = screen lane. Opaque rejection uses
; the same 16-bit addition as the C projector, including overflow.
DepthTest:
    ld a,[Deferred]
    cp 2
    jr nz,.normal
    push bc
    push hl
    ld a,c
    add a
    add LOW(Depth)
    ld c,a
    ld a,HIGH(Depth)
    adc 0
    ld b,a
    ld a,[bc]
    add 4
    inc bc
    push af
    ld a,[bc]
    adc 0
    ld b,a
    pop af
    sub [hl]
    inc hl
    ld a,b
    sbc [hl]
    pop hl
    pop bc
    jp c,ProjectHidden
.normal
    ld a,[bc]
    and a
    jp z,ProjectShow
    jp ProjectLayer+4
End:
    ASSERT @ <= $5200
