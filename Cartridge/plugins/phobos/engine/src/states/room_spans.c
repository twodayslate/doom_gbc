#pragma bank 255
#include "doom.h"
#include "room_spans.h"

typedef struct { uint8_t from, to, material, shade; } Wall;
typedef struct { uint16_t x0, x1, y0, y1; Wall walls[4]; } Room;
typedef char PackedRoomRecord[(sizeof(Room) == 24) ? 1 : -1];

typedef struct {
    uint16_t x, y;
    uint8_t valid, mission, sector, present, style[4], window, full;
} WallFan;
typedef char FitsBeforeSpriteDictionary[(sizeof(WallFan) <= 15) ? 1 : -1];

/* Bank 1 BF00 follows the far-grid directory. Bank 3 B831 follows the
   stationary background flag and ends before the sprite dictionary. */
#define RADIAL ((uint8_t *)0xbf00u)
#define FAN ((WallFan *)0xb831u)
#define ACTIVE_SPANS ROOM_SPANS_ACTIVE
#define STYLE ((uint8_t *)0xd3f1u)
/* Native columns later invalidate/reuse this dictionary for source indexing;
   no room preparation overlaps that phase or final tile publication. */
#define DISTANCE_ROWS ((uint8_t *)0xb900u)

static const uint8_t wall_index[] = {1, 3, 0, 2};
static const Rom distances = {459 - 256, (const uint8_t *)0xc000};

void reset_room_spans(void) BANKED {
    SWITCH_RAM(3);
    FAN->valid = 0;
    SWITCH_RAM(0);
}

void prepare_room_spans(void) BANKED {
    ACTIVE_SPANS = 0;
    if (!view_mode && !geometry_only) return;
    SWITCH_RAM(3);
    if (FAN->valid != (geometry_only ? 1u : 2u) || FAN->mission != G.mission || FAN->sector != G.zone ||
        (FAN->present && (FAN->x != G.x || FAN->y != G.y ||
                          (!FAN->full && (uint8_t)(G.yaw - FAN->window) > 32u)))) {
        Room room;
        Rom source = {450 - 256 + G.mission, (const uint8_t *)0xc000};
        /* Initial fields and a stationary turn beyond a partial window use
           the full circle. Only exact position changes need a bounded rebuild. */
        FAN->full = FAN->valid != (geometry_only ? 1u : 2u) ||
            FAN->mission != G.mission || FAN->sector != G.zone ||
            (FAN->x == G.x && FAN->y == G.y);
        FAN->mission = G.mission;
        FAN->sector = G.zone;
        FAN->x = G.x;
        FAN->y = G.y;
        FAN->valid = geometry_only ? 1u : 2u;
        FAN->present = 0;
        FAN->window = G.yaw - 16u;
        copy_rom(&source, sizeof(Room) * (uint16_t)G.zone, &room, sizeof(room));
        if ((room.walls[0].material & room.walls[1].material &
             room.walls[2].material & room.walls[3].material) == 255) goto done;

        /* The grid approximation can straddle a real linedef. Check the
           bounds again if the camera moves within this same grid sector. */
        FAN->present = 1;
        SWITCH_RAM(1);
        memset(RADIAL, 0, 256);
        SWITCH_RAM(2);
        memset(ROOM_SPAN_OWNERS, 0, ROOM_SPAN_OWNER_BYTES);
        /* Two closed support planes must both participate at their corner.
           A camera closer than the radial table's minimum cannot certify
           either its own perimeter or an adjacent wall's extension. */
        if (G.x < room.x0 + 8u || G.x > room.x1 - 8u ||
            G.y < room.y0 + 8u || G.y > room.y1 - 8u) goto ready;
        for (uint8_t q = 0; q < 4; ++q) {
            const Wall *wall = room.walls + wall_index[q];
            if (wall->material == 255) continue;
            int16_t along = q & 1 ? G.x - room.x0 : G.y - room.y0;
            int16_t distance = q == 0 ? room.x1 - G.x : q == 1 ? room.y1 - G.y :
                               q == 2 ? G.x - room.x0 : G.y - room.y0;
            uint8_t closed = wall->shade;
            int16_t lo = 4u * wall->from + ((closed & ROOM_SPAN_CLOSED_FROM) ? 0 : 6) - along;
            int16_t hi = 4u * wall->to - ((closed & ROOM_SPAN_CLOSED_TO) ? 0 : 6) - along;
            if (hi <= lo || distance < 8 || distance > 508) continue;
            if (q == 1 || q == 2) {
                int16_t previous = lo;
                lo = -hi;
                hi = -previous;
                closed = ((closed & ROOM_SPAN_CLOSED_FROM) ? ROOM_SPAN_CLOSED_TO : 0) |
                         ((closed & ROOM_SPAN_CLOSED_TO) ? ROOM_SPAN_CLOSED_FROM : 0);
            }
            /* Open endpoints retain the finite-line clearance. A certified
               opaque corner admits both support planes; the nearer one wins. */
            int8_t first = (int8_t)actor_bearing(distance, lo) +
                ((closed & ROOM_SPAN_CLOSED_FROM) ? -2 : 2);
            int8_t last = (int8_t)actor_bearing(distance, hi) +
                ((closed & ROOM_SPAN_CLOSED_TO) ? 2 : -2);
            if (first < -63) first = -63;
            if (last > 63) last = 63;
            /* A 96-bearing window contains the complete 64-bearing field and
               sixteen extra bearings on either side. Finite certified spans
               outside this window remain absent rather than stale. */
            SWITCH_RAM(3);
            if (!FAN->full) {
                lo = (int8_t)(G.yaw - 48u - 64u * q);
                if (lo > 63) lo -= 256;
                hi = lo + 95;
                if (lo > first) first = lo;
                if (hi < last) last = hi;
            }
            if (last < first) continue;

            /* Geometry mode deliberately never loads the wall-art table.
               Its finite source certificate and axis are sufficient. */
            uint8_t attr = 0;
            if (!geometry_only) {
                SWITCH_RAM(0);
                attr = ((uint8_t *)0xb000u)[4u * wall->material + 3];
                if (attr & 0x38) continue;
            }
            SWITCH_RAM(3);
            FAN->style[q] = ((wall->shade & 3) << 4) | (attr & 7);
            uint16_t offset = ((uint16_t)distance >> 2) * 128u;
            uint8_t fraction = distance & 3;
            /* Interpolating adjacent quarter-distance rows keeps exact camera
               movement stable even at grazing angles. Each upper-ROM read
               remains at most 64 bytes so PCM interrupts stay bounded. */
            copy_rom(&distances, offset, DISTANCE_ROWS, 64);
            copy_rom(&distances, offset + 64, DISTANCE_ROWS + 64, 64);
            if (fraction) {
                copy_rom(&distances, offset + 128, DISTANCE_ROWS + 128, 64);
                copy_rom(&distances, offset + 192, DISTANCE_ROWS + 192, 64);
            }
            for (int8_t angle = first; angle <= last; ++angle) {
                SWITCH_RAM(3);
                uint8_t a = DISTANCE_ROWS[angle + 64];
                uint8_t b = fraction ? DISTANCE_ROWS[angle + 192] : a;
                if (a == 255 || b == 255) continue;
                uint16_t sum = a + a + a + b + 2u;
                if (fraction == 2) sum = (a + b + 1u) * 2u;
                else if (fraction == 3) sum = a + b + b + b + 2u;
                else if (!fraction) sum = (uint16_t)a * 4u;
                uint8_t radial = sum >> 2;
                uint8_t bearing = 64u * q + angle + 32;
                SWITCH_RAM(1);
                if (!radial || (RADIAL[bearing] && RADIAL[bearing] <= radial)) continue;
                RADIAL[bearing] = radial;
                SWITCH_RAM(2);
                uint8_t shift = (bearing & 3u) * 2u;
                uint8_t *owner = ROOM_SPAN_OWNERS + (bearing >> 2);
                *owner = (*owner & ~(3u << shift)) | (q << shift);
            }
        }
ready:
        SWITCH_RAM(3);
    }
    if (FAN->present) {
        ACTIVE_SPANS = 1;
        memcpy(STYLE, FAN->style, 4);
        /* Certify every bearing in the complete field, including the gaps
           between native columns. Pending door probes keep the generic path. */
        if (*(uint8_t *)0xd5ebu == 255) {
            SWITCH_RAM(1);
            uint8_t i = 0;
            do { if (!RADIAL[(uint8_t)(G.yaw + i)]) break; } while (++i != 64);
            if (i == 64) ACTIVE_SPANS |= ROOM_SPANS_COMPLETE;
        }
    }
done:
    SWITCH_RAM(0);
}

/* B is the exact emitted bearing. Carry returns a certified radial quarter
   depth in C and normal-mode palette/shade in FFD4/FFD5. A==1 means the
   geometry diagnostic has already drawn its own tile representation.
   A miss preserves the input bearing in A and leaves SRAM0 mapped. */
uint8_t read_room_span(void) BANKED NAKED {
    __asm
        .globl b_geometry_column
        .globl _geometry_column
        ld a,(#0xd3f0)
        or a
        ld a,b
        jp z,55351$
        add #32
        ld l,a
        ld h,#0xbf
        ld a,#1
        ld (#0x4000),a
        ld c,(hl)
        xor a
        ld (#0x4000),a
        or c
        ld a,b
        jp z,55351$
        ldh (#0xffb5),a
        ld a,l
        ld e,a
        and #3
        ld d,a
        ld a,e
        rrca
        rrca
        and #63
        add #0xa0
        ld l,a
        ld h,#0xbf
        ld a,#2
        ld (#0x4000),a
        ld a,(hl)
        ld e,a
        ld a,d
        or a
        ld a,e
        jr z,55353$
55352$:
        rrca
        rrca
        dec d
        jr nz,55352$
55353$:
        and #3
        ld e,a
        ld a,(#_geometry_only)
        or a
        ld a,e
        jr z,55350$
        ; Source normals define x-constant walls as axis1, y-constant as0.
        and #1
        xor #1
        ld (#0xd405),a
        ld a,c
        ld (#0xd402),a
        ldh a,(#0xff9a)
        ld (#0xd404),a
        xor a
        ld (#0xd406),a
        ld (#0xd410),a
        dec a
        ld (#0xd412),a
        xor a
        ld (#0x4000),a
        ld e,#b_geometry_column
        ld hl,#_geometry_column
        call ___sdcc_bcall_ehl
        ld a,#1
        scf
        ret
55350$:
        add #0xf1
        ld l,a
        ld h,#0xd3
        xor a
        ld (#0x4000),a
        ld a,(hl)
        ld b,a
        and #7
        ldh (#0xffd4),a
        ld a,b
        swap a
        and #3
        ldh (#0xffd5),a
        xor a
        scf
        ret
55351$:
        ld a,b
        or a
        ret
    __endasm;
}
