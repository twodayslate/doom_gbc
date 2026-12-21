#pragma bank 255
#include "doom.h"
#include "source_render.h"
typedef char RapidOffsets[(offsetof(Game,door_sector)==0xb1 &&
    offsetof(Game,view_floor)==0x1d9 && SOURCE_BSP_CANVAS_ADDR==0xa700u) ? 1 : -1];
/* TABLES */

/* The ROM ray advances through the resident physical grid in five bytes
   per step. Its CALL NZ at a cell change enters D602. Preserve the ray's
   strides across an opening. Emit distance, axis, wall U and next sector
   in D700..D7FF while the ray and its intersection data are mapped. */
extern const uint8_t cast_end;
static void cast(void) NAKED {
 __asm
    jr 60001$
    push hl
    push bc
    ld a,(hl)
    ld c,a
    push de
    ldhl sp,#6
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ldh a,(#0xffe6)
    ld e,a
    ld a,l
    sub e
    ld e,a
    ld a,l
    sub #5
    ld l,a
    jr nc,60005$
    dec h
60005$:
    ld a,(hl)
    and #16
    ld b,a
    ld h,#0xb5
    ld l,e
    ld e,(hl)
    ld d,#0
    ld hl,#0xfff2
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    add hl,de
    ld d,#0xd7
    ldh a,(#0xff9c)
    ld e,a
    ld a,(hl+)
    ld (de),a
    inc e
    ld a,b
    ld (de),a
    inc e
    ld a,(hl)
    ld (de),a
    inc e
    ld a,c
    cp #253
    jr nc,60008$
    ld h,#0xb4
    ld l,a
    bit 0,(hl)
    jr nz,60009$
    inc e
    jr z,60010$
    ld a,e
    ldh (#0xff9c),a
    dec e
    ld a,c
    ld (de),a
    pop de
    pop bc
    pop hl
    ret
60010$:
    dec e
    ld a,#254
    jr 60008$
60009$:
    ld a,c
    ldh (#0xff9d),a
    ld a,#253
60008$:
    ld (de),a
    pop de
    pop bc
    pop hl
    inc sp
    inc sp
    ldh a,(#__current_bank)
    call _pcm_restore_render_bank
    ret
60001$:
    ld a,e
    ldh (#0xffe6),a
    ld (#(0xd600+60002$-_cast+1)),a
    ld a,d
    ld (#(0xd600+60002$-_cast+2)),a
    ld hl,#480
    add hl,de
    ld a,l
    ldh (#0xfff2),a
    ld a,h
    ldh (#0xfff3),a
    ld h,b
    ld l,c
    ldh a,(#0xffc0)
    ld bc,#1
    bit 0,a
    jr z,60003$
    dec bc
    dec bc
60003$:
    ld de,#64
    bit 1,a
    jr z,60004$
    ld de,#-64
60004$:
    xor a
    ldh (#0xff9c),a
    ldh a,(#0xff99)
    call _pcm_map_render_bank
    ldh a,(#0xff9a)
60002$:
    jp 0x4000
_cast_end::
 __endasm;
}

/* FF A0,A1 open interval, A2 projection origin, A3 perpendicular index,
   A4 current sector, A5 next record, A6 axis, A7 wall coordinate,
   A8 column, A9:AA output base, AB correction row, AC:AD grid origin.
   Geometry uses the game's 14 normal tile rows at full LCD width. */
static void raster(void) NAKED {
 __asm
    xor a
    ldh (#0xffa8),a
    ldh (#0xffa9),a
    dec a
    ld (#0xd420),a
    ld a,#0xa7
    ldh (#0xffaa),a
    ld a,(#0xc2d9)
    add #114
    ldh (#0xffa2),a
60100$:
    ldh a,(#0xffa8)
    ld e,a
    ld d,#0
    cp #10
    jr c,60101$
    ld a,#19
    sub e
60101$:
    ldh (#0xffab),a
    ld hl,#_angles
    add hl,de
    ld a,(#0xc197)
    add (hl)
    ld l,a
    ld a,#2
    ld (#0x4000),a
    ld h,#0xa3
    ld a,(hl)
    ldh (#0xffc0),a
    ldh a,(#0xffc3)
    or a
    jr z,60102$
    ld a,l
    add a
    jr z,60103$
    xor a
    sub l
    ld l,a
60102$:
    ldh a,(#0xffc1)
    ld h,a
    ld a,(hl)
    ldh (#0xff99),a
    inc h
    ld e,(hl)
    inc h
    ld d,(hl)
    jr 60104$
60103$:
    sbc a,a
    and #32
    ld l,a
    ldh a,(#0xffc1)
    sub #0xa0
    add l
    ld l,a
    ld h,#0xa7
    ld a,(hl+)
    ldh (#0xff99),a
    ld a,(hl+)
    ld e,a
    ld d,(hl)
60104$:
    xor a
    ld (#0x4000),a
    ld hl,#0xffb0
    ld a,(hl+)
    ld b,(hl)
    ld c,a
    call 0xd600
    ld a,#3
    ld (#0x4000),a
    xor a
    ldh (#0xffa0),a
    ldh (#0xffa5),a
    ld a,#28
    ldh (#0xffa1),a
    ldh a,(#0xff9a)
    ldh (#0xffa4),a
60105$:
    ld h,#0xd7
    ldh a,(#0xffa5)
    ld l,a
    ld e,(hl)
    inc l
    ld a,(hl+)
    ldh (#0xffa6),a
    ld a,(hl+)
    ldh (#0xffa7),a
    ld a,(hl+)
    ldh (#0xffaf),a
    ld a,l
    ldh (#0xffa5),a
    ldh a,(#0xffab)
    ld d,a
    ld hl,#_correction
    add hl,de
    ld a,(hl)
    cp #61
    jr nc,60128$
    ld b,a
    ldh a,(#0xffa6)
    ld c,a
    ldh a,(#0xffb6)
    cp c
    ld a,b
    jr nz,60128$
    ; Straight-on grid crossings lie on a 16-unit plane. Snap near
    ; roundoff to that plane using the camera's actual fraction.
    ldh a,(#0xffb7)
    ld c,a
    ld a,b
    add #2
    sub c
    jr c,60127$
    and #252
    add c
    jr 60128$
60127$:
    ld a,c
60128$:
    ldh (#0xffa3),a
    ldh a,(#0xffa4)
    ld l,a
    ld h,#0xd9
    ldh a,(#0xffaf)
    cp #253
    jr nc,60108$
    ; A continuous plane can be painted at its next boundary. Skip
    ; its two projections and both interval operations here.
    ld e,l
    ld b,(hl)
    ld l,a
    ld a,(hl)
    cp b
    jr z,60106$
    ld l,e
    call 60140$
    ld c,#0
    call 60150$
    ldh a,(#0xffaf)
    ld l,a
    ld h,#0xd9
    call 60140$
    ld c,#7
    call 60200$
60106$:
    ld h,#0xd8
    ldh a,(#0xffa4)
    ld l,a
    ld b,(hl)
    ldh a,(#0xffaf)
    ldh (#0xffa4),a
    ld l,a
    ld a,(hl)
    cp b
    jp z,60105$
    push af
    call 60144$
    pop af
    jp c,60105$
60107$:
    ldh a,(#0xffa4)
    ld l,a
    ld h,#0xd8
    call 60140$
    ld c,#6
    call 60160$
    ldh a,(#0xffa1)
    ld b,a
    ldh a,(#0xffa0)
    cp b
    jp c,60105$
    jr 60120$
60108$:
    call 60140$
    ld c,#0
    call 60150$
    ldh a,(#0xffa4)
    ld l,a
    ld h,#0xd8
    ld b,(hl)
    call 60144$
    ldh a,(#0xffaf)
60110$:
    cp #253
    jr nz,60109$
    ldh a,(#0xff9d)
    ld l,a
    ld h,#0xd9
    ld a,(hl)
    ld b,#0
    call 60205$
    ld a,#28
    ld c,#6
    call 60150$
    jr 60120$
60109$:
    ; Angle- and distance-lit masonry with shallow world-space ribs.
    ld c,#3
    cp #254
    jr z,60117$
    ld c,#5
    ldh a,(#0xffa6)
    or a
    ldh a,(#0xffc0)
    jr nz,60111$
    dec c
    bit 1,a
    ldh a,(#0xffa7)
    jr z,60112$
    cpl
60112$:
    ld b,a
    ldh a,(#0xffad)
    jr 60114$
60111$:
    bit 0,a
    ldh a,(#0xffa7)
    jr z,60113$
    cpl
60113$:
    ld b,a
    ldh a,(#0xffac)
60114$:
    add b
    ld b,a
    ldh a,(#0xffa3)
    cp #55
    jr nc,60115$
    ld a,b
    and #63
    cp #5
    jr nc,60115$
    dec c
60115$:
    ldh a,(#0xffa3)
    cp #68
    jr c,60117$
    ld a,c
    cp #4
    jr c,60117$
    dec c
60117$:
    ld a,#28
    call 60150$
60120$:
    ldh a,(#0xffa3)
    ld e,a
    ld d,#0
    ld hl,#_distance_units
    add hl,de
    ld e,(hl)
    sla e
    rl d
    sla e
    rl d
    ldh a,(#0xffa8)
    add a
    add a
    add #0xb8
    ld l,a
    adc #0xc1
    sub l
    ld h,a
    ld a,e
    ld (hl+),a
    ld a,d
    ld (hl+),a
    ld a,e
    ld (hl+),a
    ld (hl),d
    ld hl,#0xffa9
    ld a,(hl)
    add #28
    ld (hl+),a
    jr nc,60121$
    inc (hl)
60121$:
    ld hl,#0xffa8
    inc (hl)
    ld a,(hl)
    cp #20
    jp c,60100$
    xor a
    ld (#0x4000),a
    ret

    ; Active doors have an extra two world units of travel per command
    ; between collision height updates. Read the mover phase, leaving
    ; collision and timing untouched. Static upper faces stay in shadow.
60200$:
    ld e,a
    ld a,(#0xc1b1)
    inc a
    ld a,e
    jp z,60150$
    ldh a,(#0xffaf)
    ld l,a
    ld h,#0
    add hl,hl
    add hl,hl
    add hl,hl
    push de
    ld de,#0xc503
    add hl,de
    pop de
    bit 3,(hl)
    ld a,e
    jp z,60150$
    ldh a,(#0xffaf)
    ld l,a
    ld h,#0xdd
    ldh a,(#0x70)
    ld d,a
    ld a,#7
    ldh (#0x70),a
    ld b,(hl)
    ld a,d
    ldh (#0x70),a
    ld a,b
    cp #4
    ld b,#0
    jr nc,60204$
    cp #2
    ld a,(#0xcdc9)
    jr c,60203$
    cpl
    inc a
    and #3
    jr z,60204$
    sub #4
    jr 60202$
60203$:
    and #3
60202$:
    add a
    ld b,a
60204$:
    ld h,#0xd9
    ld a,(hl)
60205$:
    ; A straight-on panel often has the same perpendicular distance in
    ; several columns. Only copy a prior span with identical clip bounds
    ; in this frame. Its moving sector and eye height are still live.
    push af
    push bc
    ld hl,#0xd420
    ldh a,(#0xffaf)
    cp (hl)
    jr nz,60216$
    inc l
    ldh a,(#0xffa3)
    cp (hl)
    jr nz,60216$
    inc l
    ldh a,(#0xffa0)
    cp (hl)
    jr nz,60216$
    inc l
    ldh a,(#0xffa1)
    cp (hl)
    jr nz,60216$
    pop bc
    pop af
    inc l
    ldh a,(#0xffa0)
    ld c,a
    ld a,(hl+)
    ldh (#0xffa0),a
    sub c
    ret z
    ld b,a
    ldh a,(#0xffa9)
    add c
    ld e,a
    ldh a,(#0xffaa)
    adc #0
    ld d,a
    ld a,(hl+)
    ld h,(hl)
    ld l,a
60215$:
    ld a,(hl+)
    ld (de),a
    inc de
    dec b
    jr nz,60215$
    ret
60216$:
    ld hl,#0xd420
    ldh a,(#0xffaf)
    ld (hl+),a
    ldh a,(#0xffa3)
    ld (hl+),a
    ldh a,(#0xffa0)
    ld (hl+),a
    ld c,a
    ldh a,(#0xffa1)
    ld (hl+),a
    ld (hl+),a
    cp c
    jr nz,60217$
    pop bc
    pop af
    ret
60217$:
    ldh a,(#0xffa9)
    add c
    ld (hl+),a
    ldh a,(#0xffaa)
    adc #0
    ld (hl),a
    pop bc
    pop af
    ; D:E = height at the screen horizon relative to the door base,
    ; in quarter units. Keep the moving panel in world coordinates.
    ld c,a
    ldh a,(#0xffa2)
    add #14
    sub c
    add a
    add a
    add a
    add #41
    sub b
    ld e,a
    add a
    sbc a,a
    ld d,a
    sla e
    rl d
    sla e
    rl d
    ldh a,(#0xffa3)
    ld c,a
    ld b,#0
    ld hl,#_door_step
    add hl,bc
    ld c,(hl)
    ld l,c
    ld h,#0
    add hl,hl
    add hl,bc
    add hl,hl
    add hl,hl
    add hl,bc
    ld a,c
    srl a
    add l
    ld l,a
    jr nc,60206$
    inc h
60206$:
    add hl,de
    ldh a,(#0xffa0)
    ld e,a
    ld a,#0
    sub c
    ld c,a
    ld b,#255
    ld a,e
    or a
    jr z,60208$
60207$:
    add hl,bc
    dec a
    jr nz,60207$
60208$:
    ldh a,(#0xffa1)
    sub e
    ret z
    ld d,a
    push hl
    ldh a,(#0xffa9)
    add e
    ld l,a
    ldh a,(#0xffaa)
    adc #0
    ld h,a
    ld a,d
    ldh (#0xffb3),a
    pop de
    ; Sample broad horizontal plate seams. Stop exactly at the
    ; visible underside, keeping any foreground aperture intact.
60209$:
    bit 7,d
    jr nz,60214$
    ld a,e
    cp #12
    jr c,60212$
    and #63
    cp #8
    ld a,#3
    jr c,60213$
    bit 5,e
    ld a,#4
    jr z,60213$
    inc a
    jr 60213$
60212$:
    ld a,#6
60213$:
    ld (hl+),a
    ld a,c
    add e
    ld e,a
    ld a,b
    adc d
    ld d,a
    ldh a,(#0xffb3)
    dec a
    ldh (#0xffb3),a
    jr nz,60209$
60214$:
    ldh a,(#0xffb3)
    ld b,a
    ldh a,(#0xffa1)
    sub b
    ld (#0xd424),a
    ldh (#0xffa0),a
    ret

    ; HL points to the live biased height. Rows span [-14,+25].
60140$:
    ldh a,(#0xffa2)
    ld b,a
    ld a,(hl)
    sub b
    jr nc,60141$
    xor a
60141$:
    cp #40
    jr c,60142$
    ld a,#39
60142$:
    srl a
    ld d,a
    ldh a,(#0xffa3)
    jr nc,60143$
    or #128
60143$:
    ld e,a
    ld hl,#_bands
    add hl,de
    ld a,(hl)
    ret

60144$:
    ldh a,(#0xffa2)
    ld c,a
    ld a,b
    sub c
    ld e,a
    add #2
    ldh (#0xffae),a
    ld a,e
    cp #128
    jr c,60145$
    xor a
60145$:
    call 60141$
    ld c,#1
    jp 60160$

    ; Retire [lo,min(hi,A)) from the top of this post.
60150$:
    ld b,a
    ldh a,(#0xffa1)
    cp b
    jr nc,60151$
    ld b,a
60151$:
    ldh a,(#0xffa0)
    cp b
    ret nc
    ld e,a
    ld a,b
    ldh (#0xffa0),a
    sub e
    ld b,a
    jr 60165$
    ; Retire [max(lo,A),hi) from the bottom. Clipping is monotonic.
60160$:
    ld b,a
    ldh a,(#0xffa0)
    cp b
    jr c,60161$
    ld b,a
60161$:
    ldh a,(#0xffa1)
    sub b
    ret c
    ret z
    ld e,b
    ld b,a
    ld a,e
    ldh (#0xffa1),a
60165$:
    ldh a,(#0xffa9)
    add e
    ld l,a
    ldh a,(#0xffaa)
    adc #0
    ld h,a
    ld a,c
    cp #1
    jr z,60167$
60166$:
    ld (hl+),a
    dec b
    jr nz,60166$
    ret
60167$:
    ; Floor distance is (eye-floor)*focal/(screenY-horizon).
    ; The table has sixteen bands per live height, starting at 12.
    ldh a,(#0xffae)
    cp #22
    jr nc,60169$
    ld d,a
    ld a,e
    sub #12
    jr c,60169$
    ld e,a
    ld a,d
    swap a
    ld d,a
    and #0xf0
    or e
    ld e,a
    ld a,d
    and #0xf
    ld d,a
    push hl
    ld hl,#_floor_ramp
    add hl,de
    pop de
60168$:
    ld a,(hl+)
    ld (de),a
    inc de
    dec b
    jr nz,60168$
    ret
60169$:
    ld a,#7
    jr 60166$
 __endasm;
}

/* The ROM has 96 crossings per ray. The four outer rows of the
   resident grid are always sealed. If a biased window puts one corner
   farther away, seal just its Manhattan-96 diagonal during rendering.
   A cell reached in 96 steps satisfies |dx|+|dy|=96. Only one quadrant
   can contain such interior cells. The original grid is restored before
   the following simulation command, including any sight substitutions. */
#define GUARD_COUNT (*(uint8_t *)0xd440u)
#define GUARD_BASE (*(uint8_t **)0xd441u)
#define GUARD_STEP (*(int8_t *)0xd443u)
#define GUARD_DATA ((uint8_t *)0xd444u)
static void guard_rays(void) {
    uint8_t x=(G.x>>4)-G.cx, y=(G.y>>4)-G.cy;
    uint8_t dx=x<32 ? 63-x : x, dy=y<32 ? 63-y : y;
    GUARD_COUNT=0;
    if (dx+dy<=97) return;
    uint8_t n=dx+dy-97;
    uint8_t *p=CACHE+((uint16_t)(y<32 ? y+97-dx : y-97+dx)<<6)+(x<32 ? 62 : 1);
    int8_t step=(x<32 ? -1:1)+(y<32 ? 64:-64);
    GUARD_BASE=p; GUARD_STEP=step; GUARD_COUNT=n;
    for (uint8_t i=0;i<n;++i,p+=step) {GUARD_DATA[i]=*p; *p=254;}
}
static void release_guard(void) {
    uint8_t n=GUARD_COUNT;
    if (!n) return;
    uint8_t *p=GUARD_BASE;
    for (uint8_t i=0;i<n;++i,p+=GUARD_STEP) *p=GUARD_DATA[i];
}
void prepare_view(void) BANKED;
uint8_t render_source_bsp(void) BANKED {
    if (*(int16_t *)0xd524u == -32768) prepare_view();
    if (*(uint8_t *)0xd602!=0xe5 || *(uint8_t *)0xd603!=0xc5)
        memcpy((void *)0xd600,cast,(uint16_t)&cast_end-(uint16_t)cast);
    *(uint16_t *)0xffb0 = 0xa000u + (((G.y>>4)-G.cy)<<6)+(G.x>>4)-G.cx;
    volatile uint8_t initial=canonical_plane_sector(G.zone);
    *(uint8_t *)0xff9a=initial;
    *(uint8_t *)0xffac=G.x&0xf0;
    *(uint8_t *)0xffad=G.y&0xf0;
    uint8_t axis=255;
    if (!(G.yaw&63)) {
        axis=(G.yaw&64)>>2;
        uint8_t n=(axis ? G.y : G.x)&15;
        if (!(G.yaw&128)) n=16-n;
        *(uint8_t *)0xffb7=((n+2)>>2)&3;
    }
    *(uint8_t *)0xffb6=axis;
    apply_sight_portals(0);
    guard_rays();
    raster();
    release_guard();
    apply_sight_portals(255);
    return 1;
}
